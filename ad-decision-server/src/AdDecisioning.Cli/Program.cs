using System.Globalization;
using AdDecisioning.Domain;

// adsim: replays a seeded week of Kestrelview+ ad requests through the decision engine.
//   adsim simulate [--requests N] [--seed S]   optimal vs greedy pod assembly, audited
//   adsim bench [--requests N]                 decision latency for one engine, trace on and off
var command = args.Length > 0 ? args[0] : "simulate";
var requests = Arg("--requests", 200_000);
var seed = Arg("--seed", 7);
var inv = CultureInfo.InvariantCulture;

switch (command)
{
    case "simulate":
        Simulate();
        return 0;
    case "bench":
        Bench();
        return 0;
    default:
        Console.Error.WriteLine("usage: adsim simulate|bench [--requests N] [--seed S]");
        return 2;
}

void Simulate()
{
    var book = Kestrelview.Book(requests / 200_000.0);
    var stream = Kestrelview.Requests(requests, seed).ToList();
    Console.WriteLine(string.Create(inv, $"Kestrelview+ week of {stream.Count:N0} ad breaks, {book.Count} line items, seed {seed}"));
    Console.WriteLine();
    var results = new[]
    {
        Simulator.Run(book, stream, new GreedyPodAssembler(), shadowPrices: false),
        Simulator.Run(book, stream, new KnapsackPodAssembler(), shadowPrices: false),
        Simulator.Run(book, stream, new KnapsackPodAssembler(), shadowPrices: true),
    };

    Console.WriteLine($"{"",-34}{"greedy",14}{"knapsack",14}{"knapsack",14}");
    Console.WriteLine($"{"",-34}{"",14}{"per break",14}{"+ shadow",14}");
    Row("Revenue", r => string.Create(inv, $"£{r.RevenuePounds:N2}"));
    Row("Impressions", r => r.Impressions.ToString("N0", inv));
    Row("Break fill (all seconds)", r => r.FillRate.ToString("P1", inv));
    Row("Break fill (paid seconds)", r => r.PaidFillRate.ToString("P1", inv));
    Row("Sponsorship + guaranteed delivery", r => r.GuaranteedDelivery(book).ToString("P1", inv));
    Row("Impressions over a cap", r => r.OverCap.ToString("N0", inv));
    Row("Policy audit problems", r => r.AuditProblems.Count.ToString(inv));
    Row("Frequency-cap violations", r => r.FrequencyViolations.ToString(inv));
    Row("Abandoned breaks (released)", r => r.DroppedBreaks.ToString("N0", inv));
    Row("Decision p50 (µs)", r => r.P50Microseconds.ToString("F1", inv));
    Row("Decision p99 (µs)", r => r.P99Microseconds.ToString("F1", inv));
    Console.WriteLine();
    Console.WriteLine(string.Create(inv, $"Revenue vs greedy: per-break knapsack {(results[1].RevenuePounds / results[0].RevenuePounds) - 1:+0.00%;-0.00%}, knapsack + shadow prices {(results[2].RevenuePounds / results[0].RevenuePounds) - 1:+0.00%;-0.00%}"));
    Console.WriteLine();
    Console.WriteLine($"{"Line (goal or cap)",-24}{"goal",10}{"greedy",10}{"per break",10}{"+ shadow",10}");
    foreach (var line in book.Where(l => l.Tier != Tier.House))
    {
        Console.WriteLine(string.Create(inv, $"{line.Id,-24}{line.ImpressionGoal,10:N0}{results[0].Delivery[line.Id].Delivered,10:N0}{results[1].Delivery[line.Id].Delivered,10:N0}{results[2].Delivery[line.Id].Delivered,10:N0}"));
    }

    void Row(string label, Func<SimulationResult, string> f) =>
        Console.WriteLine($"{label,-34}{f(results[0]),14}{f(results[1]),14}{f(results[2]),14}");
}

void Bench()
{
    var book = Kestrelview.Book();
    var stream = Kestrelview.Requests(requests, seed).ToList();
    foreach (var trace in new[] { true, false, true })
    {
        var ledger = new BudgetLedger();
        var engine = new DecisionEngine(ledger, new FrequencyStore(TimeSpan.FromHours(24)), new PacingController(TrafficCurve.UkStreaming), new KnapsackPodAssembler(), new EngineSettings(IncludeTrace: trace));
        var sw = System.Diagnostics.Stopwatch.StartNew();
        var i = 0;
        foreach (var r in stream)
        {
            engine.Decide(r, book, $"b{i++}");
        }

        sw.Stop();
        Console.WriteLine(string.Create(inv, $"trace={trace,-5} {stream.Count:N0} decisions in {sw.Elapsed.TotalMilliseconds:N0} ms = {stream.Count / sw.Elapsed.TotalSeconds:N0} decisions/s single-threaded"));
    }
}

int Arg(string name, int fallback)
{
    var i = Array.IndexOf(args, name);
    return i >= 0 && i + 1 < args.Length ? int.Parse(args[i + 1], CultureInfo.InvariantCulture) : fallback;
}
