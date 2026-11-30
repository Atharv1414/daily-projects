using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Options;
using PolicyStore.Application;
using PolicyStore.Application.Policies;
using PolicyStore.Application.Projections;
using PolicyStore.Application.Serialization;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Tests;

public sealed class ManualClock(DateTimeOffset start) : TimeProvider
{
    public DateTimeOffset Now { get; set; } = start;

    public override DateTimeOffset GetUtcNow() => Now;

    public void Advance(TimeSpan by) => Now += by;
}

/// <summary>A migrated throwaway SQLite file with the real store, service and projections wired up.</summary>
public sealed class TestDb : IAsyncDisposable
{
    private readonly string _path = Path.Combine(Path.GetTempPath(), $"policystore-{Guid.NewGuid():N}.db");

    private TestDb(PolicyStoreOptions? options)
    {
        Database = new SqliteDatabase($"Data Source={_path}");
        Clock = new ManualClock(new DateTimeOffset(2026, 3, 2, 9, 0, 0, TimeSpan.Zero));
        Store = new SqliteEventStore(Database, Clock);
        Options = Microsoft.Extensions.Options.Options.Create(options ?? new PolicyStoreOptions());
        Service = new PolicyService(Store, EventSerializer.Default, Clock, Options, NullLogger<PolicyService>.Instance);
        Engine = new ProjectionEngine(Database, Store, EventSerializer.Default,
            [new PolicySummaryProjection(), new PremiumLedgerProjection(), new ClaimsRegisterProjection()],
            Clock, Options, NullLogger<ProjectionEngine>.Instance);
    }

    public SqliteDatabase Database { get; }

    public ManualClock Clock { get; }

    public SqliteEventStore Store { get; }

    public IOptions<PolicyStoreOptions> Options { get; }

    public PolicyService Service { get; }

    public ProjectionEngine Engine { get; }

    public static async Task<TestDb> CreateAsync(PolicyStoreOptions? options = null)
    {
        var db = new TestDb(options);
        await new SchemaMigrator(db.Database, NullLogger<SchemaMigrator>.Instance).MigrateAsync();
        return db;
    }

    public async Task<long> ScalarAsync(string sql)
    {
        await using var connection = await Database.OpenAsync();
        await using var command = connection.Command(sql);
        return Convert.ToInt64(await command.ExecuteScalarAsync(), System.Globalization.CultureInfo.InvariantCulture);
    }

    public async Task ExecuteAsync(string sql)
    {
        await using var connection = await Database.OpenAsync();
        await using var command = connection.Command(sql);
        await command.ExecuteNonQueryAsync();
    }

    public async ValueTask DisposeAsync()
    {
        Engine.Dispose();
        SqliteConnection.ClearAllPools();
        foreach (var suffix in new[] { "", "-wal", "-shm" })
        {
            File.Delete(_path + suffix);
        }

        await Task.CompletedTask;
    }
}

public static class Samples
{
    public static readonly DateOnly Today = new(2026, 3, 2);

    public static RiskAddress Risk(string postcode = "LS6 2AB", FloodRisk flood = FloodRisk.Low, int built = 1965) =>
        new(postcode, PropertyType.SemiDetached, built, 3, flood);

    public static Cover Cover(decimal buildings = 300_000, decimal contents = 40_000, decimal excess = 250, bool ad = false) =>
        new(Money.FromPounds(buildings), Money.FromPounds(contents), Money.FromPounds(excess), ad);

    public static QuotePolicy Quote(Cover? cover = null, RiskAddress? risk = null, int ncd = 3) =>
        new(new PolicyHolder("Priya Patel", new DateOnly(1988, 5, 14), "priya@example.co.uk"), risk ?? Risk(), cover ?? Cover(), ncd);

    public static DecisionContext Ctx(DateTimeOffset? now = null) =>
        new(Guid.Parse("8d1f6f0e-3c2b-4a7e-9f10-2b6c1d4e5f60"), now ?? new DateTimeOffset(2026, 3, 2, 9, 0, 0, TimeSpan.Zero), RateTable.Current);

    /// <summary>A live policy incepting today, bound one minute after it was quoted.</summary>
    public static PolicyState Live(Cover? cover = null, int ncd = 3)
    {
        var ctx = Ctx();
        var quoted = Apply(PolicyState.Empty, PolicyDecider.Decide(PolicyState.Empty, Quote(cover, ncd: ncd), ctx));
        return Apply(quoted, PolicyDecider.Decide(quoted, new BindPolicy(Today, PaymentPlan.Annual), ctx with { Now = ctx.Now.AddMinutes(1) }));
    }

    public static PolicyState Apply(PolicyState state, IEnumerable<IPolicyEvent> events) => events.Aggregate(state, (s, e) => s.Evolve(e));
}
