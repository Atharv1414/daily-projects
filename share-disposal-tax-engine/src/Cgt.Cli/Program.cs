using System.Diagnostics;
using System.Globalization;
using Cgt.Application;
using Cgt.Cli;
using Cgt.Domain;

CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
var clients = Option("--clients", 5_000);
var seed = Option("--seed", 7);
switch (args.FirstOrDefault())
{
    case "story":
        Story();
        return 0;
    case "compare":
        Compare(clients, seed);
        return 0;
    case "bench":
        Bench(clients, seed);
        return 0;
    default:
        Console.Error.WriteLine("Usage: cgt story | compare [--clients N] [--seed S] | bench [--clients N]");
        return 2;
}

int Option(string name, int fallback)
{
    var index = Array.IndexOf(args, name);
    return index >= 0 && index + 1 < args.Length && int.TryParse(args[index + 1], NumberStyles.None, CultureInfo.InvariantCulture, out var value) ? value : fallback;
}

// One investor, two brokers, and a purchase after the year end that changes the year before.
static void Story()
{
    const string harbourline = """
        Trade date,Reference,Action,ISIN,Units,Value (GBP),Charges (GBP),Account
        14/05/2021,H-1,Bought,GB00PENTLA07,"4,000","5,200.00",31.95,GIA
        02/04/2025,H-2,Sold,GB00PENTLA07,"4,000","2,880.00",5.95,GIA
        10/04/2025,H-3,Bought,GB00PENTLA07,"2,000","1,400.00",0.00,ISA
        """;
    const string northmoor = """
        executed_at,order_id,side,isin,quantity,price,currency,gbp_per_unit,commission_gbp,stamp_duty_gbp,account_type
        2023-06-08T09:12:00Z,N-1,buy,GB00PENTLA07,6000,72.50,GBX,,3.99,21.75,general
        2022-01-19T15:40:00Z,N-2,buy,US00KEELSO01,120,166.23,USD,0.7340,3.99,0.00,general
        2025-04-05T23:30:00Z,N-3,sell,US00KEELSO01,10,188.38,USD,0.7760,3.99,0.00,general
        2025-01-22T16:05:00Z,N-4,sell,US00KEELSO01,100,223.83,USD,0.8120,3.99,0.00,general
        """;
    const string rebuy = """
        executed_at,order_id,side,isin,quantity,price,currency,gbp_per_unit,commission_gbp,stamp_duty_gbp,account_type
        2025-04-22T08:03:00Z,N-5,buy,GB00PENTLA07,4000,71.10,GBX,,3.99,14.22,general
        """;

    var path = Path.Combine(Path.GetTempPath(), $"cgt-story-{Environment.ProcessId}.db");
    try
    {
        var store = new SqliteStore($"Data Source={path};Pooling=False");
        store.Migrate();
        var investor = new Investor("jo", "Jo Example", "marsh", 0m);
        store.AddInvestor(investor);
        var service = new TaxService(store);
        var year = new TaxYear(2024);
        store.SetIncome(investor.Id, year, 30_000m);
        service.Import(investor.Id, "harbourline", new StringReader(harbourline));
        service.Import(investor.Id, "northmoor", new StringReader(northmoor));

        Console.WriteLine("As at 5 April 2025");
        Show(service.Statement(investor, year.LastDay).Year(year)!);
        service.File(investor, year, year.LastDay);

        Console.WriteLine("\nJo buys 4,000 of the shares back at the other broker on 22 April 2025");
        service.Import(investor.Id, "northmoor", new StringReader(rebuy));
        var after = new DateOnly(2025, 5, 31);
        Show(service.Statement(investor, after).Year(year)!);

        var report = service.CompareWithFiled(investor, year, after)!;
        Console.WriteLine($"\nAmendment to {year}: tax {report.TaxFiled:C2} -> {report.TaxNow:C2}".Replace("¤", "£", StringComparison.Ordinal));
        foreach (var change in report.Changes)
        {
            Console.WriteLine($"  {change.Security} sold {change.Date:yyyy-MM-dd}: gain {change.GainFiled:#,##0.00;-#,##0.00} -> {change.GainNow:#,##0.00;-#,##0.00}");
            Console.WriteLine($"    was {change.MatchedWithFiled}; now {change.MatchedWithNow}");
        }
    }
    finally
    {
        foreach (var file in new[] { path, path + "-wal", path + "-shm" })
        {
            File.Delete(file);
        }
    }
}

static void Show(YearResult year)
{
    foreach (var disposal in year.Disposals)
    {
        Console.WriteLine($"  {disposal.Date:yyyy-MM-dd} {disposal.Security} sold {disposal.Quantity,7} for {disposal.Proceeds,10:#,##0.00}, gain {disposal.Gain,10:#,##0.00;-#,##0.00}");
        foreach (var part in disposal.Parts)
        {
            Console.WriteLine($"      {part.Rule,-9} {part.Quantity,7} cost {part.Cost,10:#,##0.00}{(part.AcquiredOn is { } on ? $"  bought {on:yyyy-MM-dd}" : string.Empty)}");
        }
    }

    Console.WriteLine($"  {year.Year}: net gain {year.Net:#,##0.00}, exempt {year.ExemptAmountUsed:#,##0.00}, taxable {year.TaxableGain:#,##0.00}, tax due {year.Tax.Highest:#,##0.00}");
}

static void Compare(int clients, int seed)
{
    var simulator = new Simulator(seed);
    var population = Enumerable.Range(1, clients).AsParallel().AsOrdered().Select(simulator.Client).ToList();
    var truth = population.AsParallel().AsOrdered().Select(c => Statement.For(c.Ledger, c.Incomes)).ToList();
    var years = truth.Sum(s => s.Years.Count(y => y.Disposals.Count > 0));
    var disposals = truth.Sum(s => s.Disposals.Count);
    var reachBack = truth.Sum(s => s.Disposals.Count(d => d.Parts.Any(p => p.Rule == MatchRule.ThirtyDay && TaxYear.Of(p.AcquiredOn!.Value) > d.Year)));
    Console.WriteLine($"{clients:#,##0} investors, {population.Sum(c => c.Ledger.Trades.Count):#,##0} trades, {disposals:#,##0} sales, {years:#,##0} investor-years with a sale");
    Console.WriteLine($"Sales touched by the 30-day rule: {(double)truth.Sum(s => s.Disposals.Count(d => d.Parts.Any(p => p.Rule == MatchRule.ThirtyDay))) / disposals * 100:0.0}%. Changed by a purchase in the next tax year: {reachBack:#,##0}");
    Console.WriteLine($"Correct tax, all years: £{truth.Sum(s => s.Years.Sum(y => y.Tax.Highest)):#,##0}\n");
    Console.WriteLine($"{"Shortcut",-32}{"years wrong",12}{"typical error",15}{"worst",10}{"overpaid",13}{"underpaid",13}");
    foreach (var (name, run) in Shortcuts.All)
    {
        var errors = population.Zip(truth).AsParallel()
            .SelectMany(pair =>
            {
                var wrong = run(pair.First);
                return pair.Second.Years.Select(y => (wrong.Year(y.Year)?.Tax.Highest ?? 0m) - y.Tax.Highest);
            })
            .Where(e => e != 0m)
            .ToList();
        var sizes = errors.Select(Math.Abs).Order().ToList();
        Console.WriteLine($"{name,-32}{100.0 * errors.Count / years,11:0.0}%{"£" + sizes[sizes.Count / 2].ToString("#,##0", CultureInfo.InvariantCulture),15}{"£" + sizes[^1].ToString("#,##0", CultureInfo.InvariantCulture),10}{"£" + errors.Where(e => e > 0).Sum().ToString("#,##0", CultureInfo.InvariantCulture),13}{"£" + (-errors.Where(e => e < 0).Sum()).ToString("#,##0", CultureInfo.InvariantCulture),13}");
    }
}

static void Bench(int clients, int seed)
{
    var simulator = new Simulator(seed);
    var population = Enumerable.Range(1, clients).AsParallel().Select(simulator.Client).ToList();
    var trades = population.Sum(c => c.Ledger.Trades.Count);
    _ = population.Take(500).Select(c => Statement.For(c.Ledger, c.Incomes)).ToList();
    var watch = Stopwatch.StartNew();
    _ = population.Select(c => Statement.For(c.Ledger, c.Incomes)).Count(s => s.Years.Count > 0);
    var one = watch.Elapsed;
    watch.Restart();
    _ = population.AsParallel().Select(c => Statement.For(c.Ledger, c.Incomes)).Count(s => s.Years.Count > 0);
    var many = watch.Elapsed;
    Console.WriteLine($"{clients:#,##0} investors, {trades:#,##0} trades");
    Console.WriteLine($"  one core : {one.TotalMilliseconds,8:#,##0} ms  ({trades / one.TotalSeconds:#,##0} trades/s)");
    Console.WriteLine($"  {Environment.ProcessorCount} cores  : {many.TotalMilliseconds,8:#,##0} ms  ({trades / many.TotalSeconds:#,##0} trades/s)");

    // The heaviest case: one person trading one share every day, twice a day, for 40 years.
    var random = new Random(seed);
    var first = new DateOnly(1986, 1, 1);
    var heavy = new List<Trade>();
    for (var day = 0; day < 14_600; day++)
    {
        var date = first.AddDays(day);
        heavy.Add(new Trade($"b{day}", "x", Wrapper.General, TradeKind.Buy, "X", date, Quantity.From(random.Next(50, 100)), 100m + random.Next(100), 5m));
        heavy.Add(new Trade($"s{day}", "x", Wrapper.General, TradeKind.Sell, "X", date, Quantity.From(random.Next(1, 75)), 100m + random.Next(100), 5m));
    }

    watch.Restart();
    var result = SecurityMatcher.Match("X", heavy, [new ShareSplit("X", first.AddDays(7_000), 3, 7)]);
    Console.WriteLine($"  one share, {heavy.Count:#,##0} trades, {result.Disposals.Count:#,##0} sales: {watch.Elapsed.TotalMilliseconds:#,##0} ms");
}
