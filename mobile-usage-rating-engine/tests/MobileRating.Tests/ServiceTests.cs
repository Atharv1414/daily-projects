using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using MobileRating.Application;
using MobileRating.Application.Persistence;
using MobileRating.Application.Pipeline;
using MobileRating.Application.Seeding;
using MobileRating.Domain;
using static MobileRating.Tests.Build;

namespace MobileRating.Tests;

public class ServiceTests
{
    private static async Task<List<RatedEvent>> AllRatedAsync(TestDb db, string msisdn = "447700900001")
    {
        var page = await db.Accounts.GetRatedAsync(msisdn, new BillingCycle(2026, 10), 1, 500);
        return [.. page.Items];
    }

    [Fact]
    public async Task Migrations_AreRecordedAndRunOnce()
    {
        await using var db = await TestDb.CreateAsync();
        Assert.Equal(0, await db.Provider.GetRequiredService<Database>().MigrateAsync());
        await using var c = await db.OpenAsync();
        Assert.Equal(2, await RatingStore.ScalarAsync(c, "SELECT COUNT(*) FROM schema_version", default));
    }

    [Fact]
    public async Task RedeliveredRecords_AreCountedAsDuplicatesAndNotRatedTwice()
    {
        await using var db = await TestDb.CreateAsync();
        await db.AddAsync(Sub());
        UsageEvent[] batch = [Call("c1", 60), Call("c2", 60, at: Oct2.AddMinutes(5))];

        var first = await db.Rating.IngestAsync(batch);
        var second = await db.Rating.IngestAsync(batch);

        Assert.Equal((2, 0), (first.Accepted, first.Duplicates));
        Assert.Equal((0, 2), (second.Accepted, second.Duplicates));
        Assert.Equal(248, (await db.Accounts.GetBalanceAsync("447700900001", new BillingCycle(2026, 10))).MinutesRemaining);
    }

    [Fact]
    public async Task OutOfOrderDelivery_ReRatesToTheSameResultAsInOrderDelivery()
    {
        // Allowance runs out on whichever call is rated last, so order matters: 249 min used, then two 2-minute calls.
        var events = new[]
        {
            Call("early", 120, at: Oct2.AddHours(1)),
            Call("late", 120, at: Oct2.AddHours(2)),
        };

        await using var inOrder = await TestDb.CreateAsync();
        await using var outOfOrder = await TestDb.CreateAsync();
        foreach (var db in new[] { inOrder, outOfOrder })
        {
            await db.AddAsync(Sub());
            await db.Rating.IngestAsync([Call("bulk-1", 120 * 60), Call("bulk-2", 129 * 60, at: Oct2.AddMinutes(1))]);
        }

        await inOrder.Rating.IngestAsync(events);
        await outOfOrder.Rating.IngestAsync([events[1]]);
        var result = await outOfOrder.Rating.IngestAsync([events[0]]);

        Assert.Equal(1, result.Rerates);
        Assert.Equal(await AllRatedAsync(inOrder), await AllRatedAsync(outOfOrder));
        var late = (await AllRatedAsync(outOfOrder)).Single(r => r.EventId == "late");
        Assert.Equal(1.10m, late.Charge);
        await using var c = await outOfOrder.OpenAsync();
        Assert.Equal(1, await RatingStore.ScalarAsync(c, "SELECT COUNT(*) FROM rerate_log", default));
    }

    [Fact]
    public async Task UnknownSubscriberAndInvalidRecords_AreRejectedWithReasons()
    {
        await using var db = await TestDb.CreateAsync();
        await db.AddAsync(Sub());
        var result = await db.Rating.IngestAsync([
            Call("ok", 60),
            Call("stranger", 60, msisdn: "447700900999"),
            Call("bad", -4),
        ]);

        Assert.Equal(1, result.Accepted);
        Assert.Equal(["stranger", "bad"], result.Rejected.Select(r => r.EventId).Order().Reverse());
        Assert.Contains("unknown subscriber", result.Rejected.Single(r => r.EventId == "stranger").Errors);
    }

    [Fact]
    public async Task ClosingACycle_IsIdempotent_AndRefusesCyclesStillOpen()
    {
        await using var db = await TestDb.CreateAsync();
        await db.AddAsync(Sub(), Sub(msisdn: "447700900002", joined: new DateOnly(2026, 11, 2)));

        await Assert.ThrowsAsync<ConflictException>(() => db.Billing.CloseCycleAsync(new BillingCycle(2026, 11)));
        var first = await db.Billing.CloseCycleAsync(new BillingCycle(2026, 10));
        var again = await db.Billing.CloseCycleAsync(new BillingCycle(2026, 10));

        Assert.Equal((1, 5.00m, false), (first.Bills, first.Total, first.AlreadyClosed));
        Assert.True(again.AlreadyClosed);
        Assert.Equal(first.Total, again.Total);
    }

    [Fact]
    public async Task LateRecordForBilledCycle_LandsOnNextBill_AndIssuedBillsAreImmutable()
    {
        await using var db = await TestDb.CreateAsync();
        await db.AddAsync(Sub("KIT-5GB"));
        await db.Rating.IngestAsync([Call("intl-1", 60, "+33612345678")]);
        await db.Billing.CloseCycleAsync(new BillingCycle(2026, 10));

        var late = await db.Rating.IngestAsync([Call("intl-2", 120, "+33612345678", at: Oct2.AddDays(20))]);
        Assert.Equal(1, late.LateRecords);

        db.Clock.Now = new DateTimeOffset(2026, 12, 2, 9, 0, 0, TimeSpan.Zero);
        await db.Billing.CloseCycleAsync(new BillingCycle(2026, 11));
        var november = await db.Billing.GetBillAsync("447700900001", new BillingCycle(2026, 11));
        var october = await db.Billing.GetBillAsync("447700900001", new BillingCycle(2026, 10));

        Assert.Equal(8.45m, october.Total);
        Assert.Contains(november.Lines, l => l.Description == "Late usage from 2026-10" && l.Amount == 0.90m);
        await using var c = await db.OpenAsync();
        await using var cmd = c.CreateCommand();
        cmd.CommandText = "UPDATE bills SET total = '0'";
        var ex = await Assert.ThrowsAsync<SqliteException>(() => cmd.ExecuteNonQueryAsync());
        Assert.Contains("immutable", ex.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task ConcurrentWritersForOneSubscriber_NeverDoubleSpendTheAllowance()
    {
        await using var db = await TestDb.CreateAsync();
        await db.AddAsync(Sub());
        // 16 tasks × 25 one-minute calls = 400 minutes against a 250-minute allowance.
        var tasks = Enumerable.Range(0, 16).Select(t => Task.Run(() => db.Rating.IngestAsync(
            [.. Enumerable.Range(0, 25).Select(i => Call($"t{t}-{i}", 60, at: Oct2.AddMinutes(t * 25 + i)))])));
        await Task.WhenAll(tasks);

        var rated = await AllRatedAsync(db);
        Assert.Equal(400, rated.Count);
        Assert.Equal(250 * 60, rated.Sum(r => r.FromAllowance));
        Assert.Equal(150 * 0.55m, rated.Sum(r => r.Charge));
    }

    [Theory]
    [InlineData(1, 1000, 2000)]
    [InlineData(4, 50, 1)]
    public async Task Pipeline_MatchesDirectIngestion_WhateverTheWorkerCountOrCapacity(int workers, int batch, int capacity)
    {
        var data = SyntheticUsage.Generate(150, 6_000, new BillingCycle(2026, 10), seed: 7);
        await using var direct = await TestDb.CreateAsync();
        await using var piped = await TestDb.CreateAsync(workers, batch, capacity);
        foreach (var db in new[] { direct, piped })
        {
            await db.AddAsync([.. data.Subscribers]);
        }

        await direct.Rating.IngestAsync([.. data.Events]);
        var csv = new StringWriter();
        await SyntheticUsage.WriteCsvAsync(data.Events, csv);
        var report = await piped.Provider.GetRequiredService<IngestionPipeline>().RunAsync(CsvUsageReader.ReadAsync(new StringReader(csv.ToString())));

        Assert.Equal(data.Events.Count, report.Rows);
        Assert.True(report.Result.Duplicates > 50, "the generator should produce duplicate deliveries");
        Assert.True(report.Result.Rejected.Count > 0, "the generator should produce malformed records");
        await using var a = await direct.OpenAsync();
        await using var b = await piped.OpenAsync();
        const string Fingerprint = "SELECT COUNT(*) || ':' || SUM(from_allowance) || ':' || SUM(CAST(ROUND(CAST(charge AS REAL) * 10000) AS INTEGER)) FROM rated_events";
        await using var ca = a.CreateCommand();
        await using var cb = b.CreateCommand();
        ca.CommandText = cb.CommandText = Fingerprint;
        Assert.Equal(await ca.ExecuteScalarAsync(), await cb.ExecuteScalarAsync());
    }

    [Fact]
    public async Task CsvReader_ReportsBadRowsWithoutStopping()
    {
        var csv = CsvUsageReader.Header + "\n" +
            "msc,1,447700900001,VOICE,2026-10-02T09:00:00Z,60,07700900123,GB\n" +
            "msc,2,447700900001,FAX,2026-10-02T09:00:00Z,60,07700900123,GB\n" +
            "msc,3,447700900001,VOICE,yesterday,60,07700900123,GB\n" +
            "msc,4,447700900001,DATA\n" +
            "\n" +
            "pgw,5,447700900001,data,2026-10-02T09:00:00Z,1048576,,fr\n";
        var rows = new List<ParsedRow>();
        await foreach (var row in CsvUsageReader.ReadAsync(new StringReader(csv)))
        {
            rows.Add(row);
        }

        Assert.Equal(5, rows.Count);
        Assert.Equal([null, "unknown usage type 'FAX'", "bad timestamp 'yesterday'", "expected 8 fields, found 4", null], rows.Select(r => r.Error));
        Assert.Equal("FR", rows[^1].Event!.Country);
    }

    [Fact]
    public async Task CsvReader_RejectsAFileWithoutTheHeader()
    {
        var rows = new List<ParsedRow>();
        await foreach (var row in CsvUsageReader.ReadAsync(new StringReader("a,b,c\n")))
        {
            rows.Add(row);
        }

        Assert.StartsWith("expected header", Assert.Single(rows).Error, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Subscriber_ValidationCollectsEveryProblem()
    {
        await using var db = await TestDb.CreateAsync();
        var ex = await Assert.ThrowsAsync<ValidationException>(() =>
            db.Accounts.UpsertAsync(new Subscriber("07700900001", "KIT-GOLD", new DateOnly(2026, 1, 1), -5m, false)));
        Assert.Equal(3, ex.Errors.Count);
    }

    [Fact]
    public void PartitionHash_IsStableAcrossProcesses() =>
        Assert.Equal(0x4F9F2CABu, IngestionPipeline.Fnv1a("hello"));
}
