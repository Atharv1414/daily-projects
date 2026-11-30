using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging.Abstractions;
using PolicyStore.Application;
using PolicyStore.Application.Policies;
using PolicyStore.Application.Serialization;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Tests;

public class EventStoreTests
{
    private static readonly EventMetadata Meta = new(null, null, "test", "Test");

    private static EventData Data(string type = "test-event") => new(type, 1, "{\"n\":1}");

    [Fact]
    public async Task Append_AssignsVersionsAndGlobalPositions()
    {
        await using var db = await TestDb.CreateAsync();
        var a = await db.Store.AppendAsync("s-1", ExpectedVersion.NoStream, [Data(), Data()], Meta);
        var b = await db.Store.AppendAsync("s-2", ExpectedVersion.NoStream, [Data()], Meta);
        Assert.Equal((1, 2, 2L), (a.FirstVersion, a.NewVersion, a.LastPosition));
        Assert.Equal(3L, b.LastPosition);
        Assert.Equal(2, await db.Store.StreamVersionAsync("s-1"));
        Assert.Equal(3, (await db.Store.ReadAllAsync(0, 10)).Count);
    }

    [Fact]
    public async Task Append_RejectsStaleExpectedVersion()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Store.AppendAsync("s-1", ExpectedVersion.NoStream, [Data()], Meta);
        var ex = await Assert.ThrowsAsync<ConcurrencyException>(() => db.Store.AppendAsync("s-1", ExpectedVersion.NoStream, [Data()], Meta));
        Assert.Equal(1, ex.Actual);
        Assert.Equal(1, await db.Store.StreamVersionAsync("s-1"));
    }

    [Fact]
    public async Task Append_SameCommandIdIsIdempotent()
    {
        await using var db = await TestDb.CreateAsync();
        var meta = Meta with { CommandId = "cmd-1" };
        var first = await db.Store.AppendAsync("s-1", ExpectedVersion.Any, [Data()], meta);
        var again = await db.Store.AppendAsync("s-1", ExpectedVersion.Any, [Data()], meta);
        Assert.False(first.Duplicate);
        Assert.True(again.Duplicate);
        Assert.Equal(first.LastPosition, again.LastPosition);
        Assert.Equal(1L, await db.ScalarAsync("SELECT COUNT(*) FROM events"));
        await Assert.ThrowsAsync<IdempotencyKeyReusedException>(() => db.Store.AppendAsync("s-2", ExpectedVersion.Any, [Data()], meta));
    }

    [Theory]
    [InlineData("UPDATE events SET payload = '{}'")]
    [InlineData("DELETE FROM events")]
    public async Task Events_AreAppendOnlyAtTheDatabase(string sql)
    {
        await using var db = await TestDb.CreateAsync();
        await db.Store.AppendAsync("s-1", ExpectedVersion.NoStream, [Data()], Meta);
        var ex = await Assert.ThrowsAsync<SqliteException>(() => db.ExecuteAsync(sql));
        Assert.Contains("append-only", ex.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Migrator_IsRepeatableAndDetectsEditedScripts()
    {
        await using var db = await TestDb.CreateAsync();
        var migrator = new SchemaMigrator(db.Database, NullLogger<SchemaMigrator>.Instance);
        Assert.Equal(0, await migrator.MigrateAsync());
        var edited = SchemaMigrator.Embedded().Select(m => m.Version == 2 ? m with { Sql = m.Sql + "\n-- edited" } : m).ToList();
        await Assert.ThrowsAsync<MigrationDriftException>(() => migrator.MigrateAsync(edited));
    }

    [Fact]
    public async Task Read_AsAtRecordedTimeIgnoresLaterEvents()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Store.AppendAsync("s-1", ExpectedVersion.Any, [Data()], Meta);
        var cut = db.Clock.Now;
        db.Clock.Advance(TimeSpan.FromHours(1));
        await db.Store.AppendAsync("s-1", ExpectedVersion.Any, [Data()], Meta);
        var asAt = await db.Store.ReadStreamAsync("s-1", recordedUpTo: cut).ToListAsync();
        Assert.Single(asAt);
    }
}

public class SerializationTests
{
    [Fact]
    public void EveryDomainEventRoundTrips()
    {
        var ctx = Samples.Ctx(Samples.Ctx().Now.AddDays(30));
        var live = Samples.Live();
        var events = new List<IPolicyEvent>();
        events.AddRange(PolicyDecider.Decide(PolicyState.Empty, Samples.Quote(), Samples.Ctx()));
        events.AddRange(PolicyDecider.Decide(live, new NotifyClaim(Samples.Today.AddDays(3), Peril.Storm, Money.FromPounds(900), "Fence"), ctx));
        events.AddRange(PolicyDecider.Decide(live, new CancelPolicy(Samples.Today.AddDays(30), "Sold"), ctx));
        foreach (var e in events)
        {
            var data = EventSerializer.Default.Serialize(e);
            var back = EventSerializer.Default.Deserialize(data.Type, data.SchemaVersion, data.Payload);
            Assert.Equal(System.Text.Json.JsonSerializer.Serialize(e, e.GetType(), EventSerializer.Json),
                System.Text.Json.JsonSerializer.Serialize(back, back.GetType(), EventSerializer.Json));
        }
    }

    [Fact]
    public void V1QuoteIsUpcastWithIptBackedOut()
    {
        const string V1 = """
            {"quoteReference":"QLEGACY0001","holder":{"name":"Old Customer","dateOfBirth":"1970-01-01","email":"o@example.co.uk"},
             "risk":{"postcode":"YO10 5DD","propertyType":"Terraced","yearBuilt":1900,"bedrooms":2,"floodRisk":"Low"},
             "cover":{"buildingsSumInsured":20000000,"contentsSumInsured":3000000,"voluntaryExcess":0,"accidentalDamage":false},
             "noClaimsYears":2,"premiumPounds":448.00,"quotedAt":"2025-02-01T10:00:00+00:00","validUntil":"2025-03-03T10:00:00+00:00"}
            """;
        var quote = Assert.IsType<QuoteIssued>(EventSerializer.Default.Deserialize("quote-issued", 1, V1));
        Assert.Equal(Money.FromPounds(448), quote.Premium.Gross);
        Assert.Equal(Money.FromPounds(400), quote.Premium.Net);
        Assert.Equal(Money.FromPounds(48), quote.Premium.Ipt);
        Assert.Equal("HOME-2025.1", quote.RateVersion);
    }

    [Fact]
    public void V1ClaimGetsUnspecifiedPeril()
    {
        const string V1 = """{"claimId":"HH1-C01","lossDate":"2025-05-01","reserve":50000,"description":"Old","notifiedAt":"2025-05-02T10:00:00+00:00"}""";
        Assert.Equal(Peril.Unspecified, Assert.IsType<ClaimNotified>(EventSerializer.Default.Deserialize("claim-notified", 1, V1)).Peril);
    }

    [Fact]
    public void FutureVersionsAndUnknownTypesAreRefused()
    {
        Assert.Throws<UnknownEventException>(() => EventSerializer.Default.Deserialize("quote-issued", 3, "{}"));
        Assert.Throws<UnknownEventException>(() => EventSerializer.Default.Deserialize("policy-teleported", 1, "{}"));
    }

    [Fact]
    public void MissingUpcasterFailsAtStartup() =>
        Assert.Throws<InvalidOperationException>(() => new EventSerializer([new QuoteIssuedV1ToV2()]));
}

public class PolicyServiceTests
{
    [Fact]
    public async Task LegacyV1EventsInTheLogLoadThroughUpcasters()
    {
        await using var db = await TestDb.CreateAsync();
        var id = Guid.NewGuid();
        const string V1 = """
            {"quoteReference":"QLEGACY0002","holder":{"name":"Old Customer","dateOfBirth":"1970-01-01","email":"o@example.co.uk"},
             "risk":{"postcode":"YO10 5DD","propertyType":"Terraced","yearBuilt":1900,"bedrooms":2,"floodRisk":"Low"},
             "cover":{"buildingsSumInsured":20000000,"contentsSumInsured":3000000,"voluntaryExcess":0,"accidentalDamage":false},
             "noClaimsYears":2,"premiumPounds":448.00,"quotedAt":"2026-03-01T10:00:00+00:00","validUntil":"2026-03-31T10:00:00+00:00"}
            """;
        await db.Store.AppendAsync(PolicyService.StreamId(id), ExpectedVersion.NoStream, [new EventData("quote-issued", 1, V1)], new EventMetadata(null, null, "migration", "Import"));
        var bound = await db.Service.ExecuteAsync(id, new BindPolicy(Samples.Today, PaymentPlan.Annual), new CommandContext("uma"));
        Assert.Equal(PolicyStatus.Live, bound.State.Status);
        Assert.Equal(Money.FromPounds(448), bound.State.WrittenPremium);
    }

    [Fact]
    public async Task Snapshots_GiveTheSameStateAsFullReplay()
    {
        await using var db = await TestDb.CreateAsync(new PolicyStoreOptions { SnapshotEvery = 5 });
        var quote = await db.Service.QuoteAsync(Samples.Quote(), new CommandContext("uma"));
        var id = quote.PolicyId;
        await db.Service.ExecuteAsync(id, new BindPolicy(Samples.Today, PaymentPlan.Annual), new CommandContext("uma"));
        for (var i = 1; i <= 12; i++)
        {
            db.Clock.Advance(TimeSpan.FromDays(1));
            await db.Service.ExecuteAsync(id, new AdjustCover(Samples.Today.AddDays(i), Samples.Cover(contents: 40_000 + (i * 1_000)), null, $"Change {i}"), new CommandContext("uma"));
        }

        var fast = await db.Service.LoadAsync(id);
        var slow = await db.Service.LoadAsync(id, useSnapshot: false);
        Assert.True(fast.FromSnapshot);
        Assert.Equal(14, fast.Version);
        Assert.Equal(System.Text.Json.JsonSerializer.Serialize(slow.State, EventSerializer.Json), System.Text.Json.JsonSerializer.Serialize(fast.State, EventSerializer.Json));
        Assert.Equal(10L, await db.ScalarAsync("SELECT stream_version FROM snapshots"));
    }

    [Fact]
    public async Task AsAt_ShowsWhatWasKnownAtTheTime()
    {
        await using var db = await TestDb.CreateAsync();
        var id = (await db.Service.QuoteAsync(Samples.Quote(), new CommandContext("uma"))).PolicyId;
        await db.Service.ExecuteAsync(id, new BindPolicy(Samples.Today, PaymentPlan.Annual), new CommandContext("uma"));
        var beforeClaim = db.Clock.Now;
        db.Clock.Advance(TimeSpan.FromDays(10));
        await db.Service.ExecuteAsync(id, new NotifyClaim(Samples.Today.AddDays(2), Peril.EscapeOfWater, Money.FromPounds(4000), "Burst pipe"), new CommandContext("cal"));
        Assert.Empty((await db.Service.LoadAsync(id, beforeClaim)).State.Claims);
        Assert.Single((await db.Service.LoadAsync(id)).State.Claims);
    }

    [Fact]
    public async Task ConcurrentWritersAreRetriedAndNothingIsLost()
    {
        await using var db = await TestDb.CreateAsync(new PolicyStoreOptions { MaxConcurrencyRetries = 20 });
        var id = (await db.Service.QuoteAsync(Samples.Quote(), new CommandContext("uma"))).PolicyId;
        await db.Service.ExecuteAsync(id, new BindPolicy(Samples.Today, PaymentPlan.Annual), new CommandContext("uma"));
        db.Clock.Advance(TimeSpan.FromDays(20));
        var tasks = Enumerable.Range(1, 12).Select(i => Task.Run(() => db.Service.ExecuteAsync(id,
            new NotifyClaim(Samples.Today.AddDays(i), Peril.Storm, Money.FromPounds(500), $"Tile {i}"), new CommandContext("cal"))));
        await Task.WhenAll(tasks);
        var state = (await db.Service.LoadAsync(id)).State;
        Assert.Equal(12, state.Claims.Count);
        Assert.Equal(12, state.Claims.Select(c => c.ClaimId).Distinct().Count());
        Assert.Equal(14L, await db.ScalarAsync("SELECT MAX(stream_version) FROM events"));
    }

    [Fact]
    public async Task PinnedVersionIsNotRetried()
    {
        await using var db = await TestDb.CreateAsync();
        var id = (await db.Service.QuoteAsync(Samples.Quote(), new CommandContext("uma"))).PolicyId;
        await Assert.ThrowsAsync<ConcurrencyException>(() =>
            db.Service.ExecuteAsync(id, new BindPolicy(Samples.Today, PaymentPlan.Annual), new CommandContext("uma", ExpectedVersion: 0)));
    }

    [Fact]
    public async Task RetriedCommandReturnsTheOriginalResult()
    {
        await using var db = await TestDb.CreateAsync();
        var first = await db.Service.QuoteAsync(Samples.Quote(), new CommandContext("uma", "quote-key-1"));
        var bind = new BindPolicy(Samples.Today, PaymentPlan.Monthly);
        var bound = await db.Service.ExecuteAsync(first.PolicyId, bind, new CommandContext("uma", "bind-key-1"));
        var replay = await db.Service.ExecuteAsync(first.PolicyId, bind, new CommandContext("uma", "bind-key-1"));
        var requote = await db.Service.QuoteAsync(Samples.Quote(), new CommandContext("uma", "quote-key-1"));
        Assert.True(replay.Duplicate);
        Assert.Equal(bound.Version, replay.Version);
        Assert.IsType<PolicyBound>(Assert.Single(replay.Events));
        Assert.Equal(first.PolicyId, requote.PolicyId);
        Assert.Equal(2L, await db.ScalarAsync("SELECT COUNT(*) FROM events"));
    }

    [Fact]
    public async Task CommandsOnUnknownPoliciesAreNotFound()
    {
        await using var db = await TestDb.CreateAsync();
        await Assert.ThrowsAsync<PolicyNotFoundException>(() => db.Service.ExecuteAsync(Guid.NewGuid(), new RenewPolicy(), new CommandContext("uma")));
    }
}
