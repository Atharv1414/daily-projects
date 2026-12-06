using System.Diagnostics;
using System.Globalization;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using MobileRating.Application;
using MobileRating.Application.Persistence;
using MobileRating.Application.Pipeline;
using MobileRating.Application.Seeding;
using MobileRating.Application.Services;
using MobileRating.Domain;

// Usage:
//   dotnet run --project src/MobileRating.Cli -- demo
//   dotnet run -c Release --project src/MobileRating.Cli -- bench [subscribers] [events] [workers]
//   dotnet run --project src/MobileRating.Cli -- generate <subscribers> <events> <out.csv>
var command = args.Length > 0 ? args[0] : "demo";
var cycle = new BillingCycle(2026, 10);
var clock = new FixedClock(new DateTimeOffset(2026, 11, 3, 9, 0, 0, TimeSpan.Zero));

switch (command)
{
    case "generate":
        {
            var data = SyntheticUsage.Generate(Arg(1, 2_000), Arg(2, 100_000), cycle);
            await using var writer = new StreamWriter(args.Length > 3 ? args[3] : "usage.csv");
            await SyntheticUsage.WriteCsvAsync(data.Events, writer);
            Console.WriteLine($"Wrote {data.Events.Count:N0} records for {data.Subscribers.Count:N0} subscribers");
            break;
        }

    case "bench":
        await BenchAsync(Arg(1, 5_000), Arg(2, 200_000), Arg(3, 4));
        break;

    default:
        await DemoAsync();
        break;
}

int Arg(int index, int fallback) => args.Length > index ? int.Parse(args[index], CultureInfo.InvariantCulture) : fallback;

async Task BenchAsync(int subscribers, int events, int workers)
{
    var data = SyntheticUsage.Generate(subscribers, events, cycle);
    Console.WriteLine($"Generated {data.Events.Count:N0} records ({subscribers:N0} subscribers, seed 42)");

    // 1. The pure rating function, no I/O.
    var states = new Dictionary<string, CycleState>(StringComparer.Ordinal);
    var subs = data.Subscribers.ToDictionary(s => s.Msisdn, StringComparer.Ordinal);
    var valid = data.Events.Where(e => subs.ContainsKey(e.Msisdn) && UsageValidator.Validate(e, clock.GetUtcNow()).Count == 0).ToList();
    var sw = Stopwatch.StartNew();
    foreach (var e in valid)
    {
        var s = subs[e.Msisdn];
        if (!states.TryGetValue(e.Msisdn, out var state))
        {
            state = states[e.Msisdn] = new CycleState();
        }

        _ = Rater.Rate(e, PlanCatalogue.Find(s.PlanCode)!, s, state);
    }

    sw.Stop();
    Console.WriteLine($"Rater (in memory):  {valid.Count / sw.Elapsed.TotalSeconds,12:N0} records/s");

    // 2. End to end: CSV → channels → workers → SQLite (WAL), with idempotency and re-rating.
    foreach (var w in new[] { 1, workers })
    {
        var path = Path.Combine(Path.GetTempPath(), $"rating-bench-{Guid.NewGuid():N}.db");
        try
        {
            await using var provider = Build(path, w, LogLevel.Warning);
            await SeedAsync(provider, data.Subscribers);
            var csv = new StringWriter();
            await SyntheticUsage.WriteCsvAsync(data.Events, csv);
            var report = await provider.GetRequiredService<IngestionPipeline>().RunAsync(CsvUsageReader.ReadAsync(new StringReader(csv.ToString())));
            Console.WriteLine($"Pipeline ({w} worker{(w == 1 ? "" : "s")}): {report.RowsPerSecond,12:N0} rows/s  " +
                $"accepted {report.Result.Accepted:N0}, duplicates {report.Result.Duplicates:N0}, rejected {report.Result.Rejected.Count:N0}, re-rates {report.Result.Rerates:N0} ({report.Result.Replayed:N0} records replayed), batches {report.Batches:N0}");
        }
        finally
        {
            Microsoft.Data.Sqlite.SqliteConnection.ClearAllPools();
            foreach (var f in new[] { path, path + "-wal", path + "-shm" })
            {
                File.Delete(f);
            }
        }
    }
}

async Task DemoAsync()
{
    var path = Path.Combine(Path.GetTempPath(), $"rating-demo-{Guid.NewGuid():N}.db");
    try
    {
        await using var provider = Build(path, 2, LogLevel.Warning);
        var amira = new Subscriber("447700900101", "KIT-BASIC", new DateOnly(2026, 10, 1), SpendCap: 10m, PremiumOptIn: false);
        var tom = new Subscriber("447700900202", "KIT-30GB", new DateOnly(2026, 10, 16), SpendCap: null, PremiumOptIn: true);
        await SeedAsync(provider, [amira, tom]);

        var t = new DateTimeOffset(2026, 10, 2, 8, 0, 0, TimeSpan.FromHours(1));
        var mb = Rater.BytesPerMb;
        UsageEvent E(string id, string who, UsageType type, int day, long qty, string? called = null, string country = "GB") =>
            new("msc-lon-01", id, who, type, t.AddDays(day), qty, called, country);
        var events = new List<UsageEvent>
        {
            E("a1", amira.Msisdn, UsageType.Voice, 0, 200 * 60, "07700900555"),
            E("a2", amira.Msisdn, UsageType.Voice, 1, 70 * 60, "02079460000"),
            E("a3", amira.Msisdn, UsageType.Voice, 2, 120, "08445556666"),
            E("a4", amira.Msisdn, UsageType.Voice, 3, 300, "09065556666"),
            E("a5", amira.Msisdn, UsageType.Data, 5, 900 * mb),
            E("a6", amira.Msisdn, UsageType.Data, 9, 300 * mb, country: "ES"),
            E("a7", amira.Msisdn, UsageType.Data, 10, 400 * mb, country: "ES"),
            E("a8", amira.Msisdn, UsageType.Voice, 11, 40, "999"),
            E("a9", amira.Msisdn, UsageType.Voice, 12, 600, "+919876543210"),
            E("t1", tom.Msisdn, UsageType.Data, 16, 12_000 * mb, country: "FR"),
            E("t2", tom.Msisdn, UsageType.Data, 17, 6_000 * mb, country: "FR"),
            E("t3", tom.Msisdn, UsageType.Voice, 18, 95, "+12125550100", "US"),
            E("t4", tom.Msisdn, UsageType.Voice, 20, 240, "09065550123"),
        };

        var rating = provider.GetRequiredService<RatingService>();
        var late = events[^1] with { EventId = "t0-late", StartedAt = t.AddDays(15), CalledNumber = "07700900999", Quantity = 61 };
        Print("Batch 1 (13 records)", await rating.IngestAsync(events));
        Print("Redelivered batch 1", await rating.IngestAsync(events));
        Print("Out-of-order record for Tom", await rating.IngestAsync([late]));

        var billing = provider.GetRequiredService<BillingService>();
        var run = await billing.CloseCycleAsync(cycle);
        Console.WriteLine($"\nBill run {run.Cycle}: {run.Bills} bills, £{run.Total:N2}");
        foreach (var s in new[] { amira, tom })
        {
            var bill = await billing.GetBillAsync(s.Msisdn, cycle);
            Console.WriteLine($"\n  {s.Msisdn} · {bill.PlanCode} · {bill.RatedEvents} records");
            foreach (var line in bill.Lines)
            {
                Console.WriteLine($"    {line.Description,-50} {line.Items,4}  £{line.Amount,7:N2}");
            }

            Console.WriteLine($"    {"Total (VAT £" + bill.VatIncluded.ToString("N2", CultureInfo.InvariantCulture) + " included)",-50}       £{bill.Total,7:N2}");
        }

        var lateCall = E("a10-late", amira.Msisdn, UsageType.Voice, 20, 300, "+33612345678");
        Print("\nLate record for the closed October cycle", await rating.IngestAsync([lateCall]));
        var balance = await provider.GetRequiredService<AccountService>().GetBalanceAsync(amira.Msisdn, cycle);
        Console.WriteLine($"  Amira October: {balance.MinutesRemaining} min left, charges £{balance.ChargesToDate:N2} of £{balance.SpendCap:N2} cap, cap reached: {balance.CapReached}");
    }
    finally
    {
        Microsoft.Data.Sqlite.SqliteConnection.ClearAllPools();
        foreach (var f in new[] { path, path + "-wal", path + "-shm" })
        {
            File.Delete(f);
        }
    }
}

static void Print(string title, IngestResult r) =>
    Console.WriteLine($"{title}: accepted {r.Accepted}, duplicates {r.Duplicates}, late {r.LateRecords}, re-rates {r.Rerates}, rejected {r.Rejected.Count}");

ServiceProvider Build(string path, int workers, LogLevel level)
{
    var services = new ServiceCollection();
    services.AddLogging(b => b.AddSimpleConsole(o => o.SingleLine = true).SetMinimumLevel(level));
    services.AddSingleton(Options.Create(new RatingOptions { ConnectionString = $"Data Source={path}", Workers = workers }));
    services.AddMobileRating();
    services.AddSingleton<TimeProvider>(clock);
    return services.BuildServiceProvider();
}

static async Task SeedAsync(ServiceProvider provider, IEnumerable<Subscriber> subscribers)
{
    await provider.GetRequiredService<Database>().MigrateAsync();
    var accounts = provider.GetRequiredService<AccountService>();
    foreach (var s in subscribers)
    {
        await accounts.UpsertAsync(s);
    }
}

/// <summary>A clock pinned to a moment after the demo cycle has ended.</summary>
internal sealed class FixedClock(DateTimeOffset now) : TimeProvider
{
    public override DateTimeOffset GetUtcNow() => now;
}
