using System.Diagnostics;
using System.Globalization;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Screening.Application.Persistence;
using Screening.Application.Pipeline;
using Screening.Application.Seeding;
using Screening.Domain;

// Usage: dotnet run -c Release --project src/Screening.Bench -- [customers] [seed]
var inv = CultureInfo.InvariantCulture;
var customers = args.Length > 0 ? int.Parse(args[0], inv) : 5_000;
var seed = args.Length > 1 ? int.Parse(args[1], inv) : 42;
const int days = 90;
const int warmup = 30;

var clock = Stopwatch.StartNew();
var bank = SyntheticBank.Generate(customers, days, warmup, seed);
var countFrom = bank.Start.AddDays(warmup);
var counted = bank.Payments.Count(p => p.At >= countFrom);
Console.WriteLine(string.Create(inv, $"Synthetic bank: {customers:N0} customers, {bank.Directory.Count:N0} directory accounts, {bank.Payments.Count:N0} payments over {days} days ({counted:N0} scored after a {warmup}-day warm-up), generated in {clock.ElapsedMilliseconds} ms"));
Console.WriteLine();

static void Print(EvaluationResult r) => Console.WriteLine(string.Create(CultureInfo.InvariantCulture,
    $"| {r.Name,-34} | {r.Precision,9:P1} | {r.Recall,6:P1} | {r.ValueRecall,9:P1} | {r.VictimProtectionRate,8:P1} | {r.InterventionRate,9:P2} | {r.FalsePositivesPer1000Genuine,8:0.0} | {r.FalsePositiveRatio,6:0.0} |"));

Console.WriteLine("| Strategy                           | Precision | Recall | £ recall  | Victims  | Hold rate | FP/1000  | FP:TP  |");
Console.WriteLine("|------------------------------------|-----------|--------|-----------|----------|-----------|----------|--------|");
var main = Evaluator.Run(bank, RiskThresholds.Default, countFrom, feedback: true, name: "rules (hold 40, block 75)");
Print(Evaluator.NaiveBaseline(bank, countFrom));
Print(Evaluator.Run(bank, RiskThresholds.Default, countFrom, feedback: false, name: "rules, no analyst feedback"));
Print(main);
foreach (var hold in new[] { 30, 50, 60 })
{
    Print(Evaluator.Run(bank, new RiskThresholds(hold, 75, Math.Min(hold, 30)), countFrom, true, $"rules (hold {hold}, block 75)"));
}

Console.WriteLine();
Console.WriteLine("| Typology            | Payments | Caught | Victims | Protected |");
Console.WriteLine("|---------------------|----------|--------|---------|-----------|");
foreach (var t in main.ByTypology)
{
    Console.WriteLine(string.Create(inv, $"| {t.Typology,-19} | {t.Payments,8} | {t.Caught,6} | {t.Victims,7} | {t.VictimsProtected,9} |"));
}

Console.WriteLine();
Console.WriteLine("Signals on genuine payments that were held (why customers get friction):");
foreach (var (code, count) in main.FalsePositiveSignals)
{
    Console.WriteLine(string.Create(inv, $"  {code,-22} {count,6:N0}  ({(double)count / main.FalsePositives:P0} of false positives)"));
}

Console.WriteLine();

// Engine only: scoring cost with no I/O.
var store = new ProfileStore();
foreach (var c in bank.Customers)
{
    store.AddCustomer(c.Id, c.Vulnerable);
}

var directory = bank.Directory.ToDictionary(d => d.SortCode + "-" + d.AccountNumber, StringComparer.Ordinal);
clock.Restart();
foreach (var p in bank.Payments)
{
    var key = p.Request.Payee.Key;
    var holder = directory[key];
    var cop = PayeeNameMatcher.Check(p.Request.PayeeName, p.Request.PayeeKind, holder.HolderName, holder.Kind);
    var input = new ScreeningInput(p.Request.CustomerId, p.Request.Payee, p.Request.Amount, p.Request.Reference, p.Request.Channel, p.Request.NewDevice, p.At, cop, store.IsMule(key), holder.Kind);
    var a = RiskEngine.Assess(input, store.Customer(p.Request.CustomerId)!, store.Beneficiary(key));
    store.Record(p.Request.CustomerId, new PaymentEvent(p.At, p.Request.Amount, key), a.Decision == Decision.Release);
}

var engineSeconds = clock.Elapsed.TotalSeconds;
Console.WriteLine(string.Create(inv, $"Engine only (CoP + rules + profile update): {bank.Payments.Count / engineSeconds:N0} payments/s, {engineSeconds * 1e6 / bank.Payments.Count:0.0} µs each"));

// Full processor against SQLite: the effect of committing in batches.
var sample = bank.Payments.Take(Math.Min(6_000, bank.Payments.Count)).ToList();
foreach (var batch in new[] { 1, 16, 64, 256 })
{
    var path = Path.Combine(Path.GetTempPath(), $"screening-bench-{Guid.NewGuid():N}.db");
    var options = new DbContextOptionsBuilder<ScreeningDbContext>().UseSqlite($"Data Source={path}").AddInterceptors(new SqlitePragmas()).Options;
    await using (var setup = new ScreeningDbContext(options))
    {
        await setup.Database.EnsureCreatedAsync();
        setup.Customers.AddRange(bank.Customers.Select(c => new CustomerRow { Id = c.Id, Name = c.Name, SortCode = c.Account.SortCode, AccountNumber = c.Account.AccountNumber, BirthYear = c.BirthYear, Vulnerable = c.Vulnerable }));
        setup.Directory.AddRange(bank.Directory.Select(d => new DirectoryAccountRow { SortCode = d.SortCode, AccountNumber = d.AccountNumber, HolderName = d.HolderName, Kind = d.Kind, Psp = d.Psp }));
        await setup.SaveChangesAsync();
    }

    var processor = new ScreeningProcessor(new ProfileStore(), RiskThresholds.Default);
    var latencies = new List<double>();
    clock.Restart();
    foreach (var chunk in sample.Chunk(batch))
    {
        var started = clock.Elapsed.TotalMilliseconds;
        await using var db = new ScreeningDbContext(options);
        var work = chunk.Select(p => (WorkItem)new ScreenWork(p.Request, p.At, new TaskCompletionSource<PaymentOutcome>())).ToList();
        await processor.ProcessAsync(db, work, CancellationToken.None);
        latencies.Add(clock.Elapsed.TotalMilliseconds - started);
    }

    var seconds = clock.Elapsed.TotalSeconds;
    latencies.Sort();
    Console.WriteLine(string.Create(inv, $"SQLite pipeline, batch {batch,3}: {sample.Count / seconds,7:N0} payments/s, p50 batch commit {latencies[latencies.Count / 2],6:0.00} ms, p99 {latencies[(int)(latencies.Count * 0.99)],6:0.00} ms"));
    SqliteConnection.ClearAllPools();
    foreach (var suffix in new[] { "", "-wal", "-shm" })
    {
        File.Delete(path + suffix);
    }
}
