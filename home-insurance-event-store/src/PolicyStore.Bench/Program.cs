using System.Diagnostics;
using System.Globalization;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Options;
using PolicyStore.Application;
using PolicyStore.Application.Policies;
using PolicyStore.Application.Projections;
using PolicyStore.Application.Queries;
using PolicyStore.Application.Seeding;
using PolicyStore.Application.Serialization;
using PolicyStore.Domain;
using PolicyStore.EventStore;

// Usage: dotnet run -c Release --project src/PolicyStore.Bench -- [policies] [seed]
var policies = args.Length > 0 ? int.Parse(args[0], CultureInfo.InvariantCulture) : 5000;
var seed = args.Length > 1 ? int.Parse(args[1], CultureInfo.InvariantCulture) : 42;
var path = Path.Combine(Path.GetTempPath(), $"policystore-bench-{Guid.NewGuid():N}.db");
var database = new SqliteDatabase($"Data Source={path}");
try
{
    await new SchemaMigrator(database, NullLogger<SchemaMigrator>.Instance).MigrateAsync();

    // 1. Write path: a year of a home book through the real command path.
    var report = await PortfolioSimulator.RunAsync(database, policies, seed, new DateTimeOffset(2025, 1, 6, 9, 0, 0, TimeSpan.Zero));
    var store = new SqliteEventStore(database, TimeProvider.System);
    var head = await store.HeadPositionAsync();
    Console.WriteLine($"Simulated {report.Policies:N0} policies: {report.Commands:N0} commands ({report.Accepted:N0} accepted, {report.Rejected:N0} refused by rules), {head:N0} events");
    Console.WriteLine($"  write path: {report.Commands / report.Elapsed.TotalSeconds:N0} commands/s (load + decide + append, one transaction each)");
    Console.WriteLine($"  refusals: {string.Join(", ", report.RejectionsByCode.OrderByDescending(kv => kv.Value).Select(kv => $"{kv.Key} {kv.Value}"))}");

    // 2. Projections: rebuild everything from position 0.
    var options = Options.Create(new PolicyStoreOptions());
    using var engine = new ProjectionEngine(database, store, EventSerializer.Default,
        [new PolicySummaryProjection(), new PremiumLedgerProjection(), new ClaimsRegisterProjection()], TimeProvider.System, options, NullLogger<ProjectionEngine>.Instance);
    var sw = Stopwatch.StartNew();
    var applied = await engine.CatchUpAsync();
    Console.WriteLine($"Projections: {applied:N0} event applications in {sw.ElapsedMilliseconds:N0} ms ({applied / sw.Elapsed.TotalSeconds:N0}/s across 3 read models)");

    // 3. Long streams: replay cost with and without a snapshot.
    var service = new PolicyService(store, EventSerializer.Default, new FixedClock(new DateTimeOffset(2026, 3, 2, 9, 0, 0, TimeSpan.Zero)),
        Options.Create(new PolicyStoreOptions { SnapshotEvery = 50 }), NullLogger<PolicyService>.Instance);
    var id = (await service.QuoteAsync(PortfolioSimulator.RandomQuote(new Random(1), new DateOnly(2026, 3, 2)), new CommandContext("bench"))).PolicyId;
    await service.ExecuteAsync(id, new BindPolicy(new DateOnly(2026, 3, 2), PaymentPlan.Annual), new CommandContext("bench"));
    var current = (await service.LoadAsync(id)).State.Cover!;
    for (var i = 0; i < 498; i++)
    {
        var cover = current with { ContentsSumInsured = current.ContentsSumInsured + Money.FromPounds(i % 2 == 0 ? 1000 : -1000) };
        await service.ExecuteAsync(id, new AdjustCover(new DateOnly(2026, 3, 2), cover, null, "bench"), new CommandContext("bench"));
        current = cover;
    }

    double Time(bool useSnapshot)
    {
        var timer = Stopwatch.StartNew();
        for (var i = 0; i < 200; i++)
        {
            service.LoadAsync(id, useSnapshot: useSnapshot).GetAwaiter().GetResult();
        }

        return timer.Elapsed.TotalMilliseconds / 200;
    }

    Time(true);
    var full = Time(false);
    var snap = Time(true);
    Console.WriteLine($"500-event stream load: full replay {full:F2} ms, from snapshot {snap:F2} ms ({full / snap:F1}x faster)");

    // 4. Reports straight from the read models.
    var queries = new PolicyQueries(database);
    var months = await queries.WrittenPremiumAsync();
    Console.WriteLine();
    Console.WriteLine("Month    New business    Renewals  Adjustments  Cancellations   Net GWP     Cumulative");
    foreach (var m in months)
    {
        Console.WriteLine($"{m.Month}  {P(m.NewBusinessPence),12} {P(m.RenewalPence),11} {P(m.AdjustmentPence),12} {P(m.CancellationPence),14} {P(m.NetPence),11} {P(m.CumulativeNetPence),13}");
    }

    Console.WriteLine();
    Console.WriteLine("Peril              Claims  Open  Settled  Withdrawn        Paid   Avg paid");
    foreach (var c in await queries.ClaimsByPerilAsync())
    {
        Console.WriteLine($"{c.Peril,-17} {c.Claims,7} {c.Open,5} {c.Settled,8} {c.Withdrawn,10} {P(c.PaidPence),11} {P(c.AveragePaidPence),10}");
    }

    Console.WriteLine();
    Console.WriteLine("Worst 5 postcode areas by loss ratio (min 30 policies):");
    foreach (var a in (await queries.AreaPerformanceAsync(30)).Take(5))
    {
        Console.WriteLine($"  #{a.Rank} {a.PostcodeArea,-3} written {P(a.WrittenPence),10}  paid {P(a.PaidClaimsPence),10}  loss ratio {a.LossRatio:P1}");
    }
}
finally
{
    SqliteConnection.ClearAllPools();
    foreach (var suffix in new[] { "", "-wal", "-shm" })
    {
        File.Delete(path + suffix);
    }
}

static string P(long pence) => (pence < 0 ? "-£" : "£") + Math.Abs(pence / 100m).ToString("#,##0", CultureInfo.InvariantCulture);

internal sealed class FixedClock(DateTimeOffset now) : TimeProvider
{
    public override DateTimeOffset GetUtcNow() => now;
}
