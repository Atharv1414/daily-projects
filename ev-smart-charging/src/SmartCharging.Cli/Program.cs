using System.Diagnostics;
using System.Globalization;
using SmartCharging.Domain;

// Offline tools: compare strategies over many synthetic days, and time the planners.
//   simulate [--days 28] [--seed 1] [--flex] [--busy 1.0] [--carbon 2]
//   bench    [--repeats 5]
var command = args.FirstOrDefault() ?? "simulate";
var options = Args.Parse(args.Skip(1));
var culture = CultureInfo.InvariantCulture;

switch (command)
{
    case "simulate":
        Simulate(options.Int("days", 28), options.Int("seed", 1), options.Flag("flex"), options.Double("busy", 1.0), options.Decimal("carbon", 2m));
        break;
    case "bench":
        Bench(options.Int("repeats", 5));
        break;
    default:
        Console.Error.WriteLine("usage: smartcharging simulate|bench [options]");
        Environment.ExitCode = 2;
        break;
}

void Simulate(int days, int seed, bool flex, double busy, decimal carbon)
{
    const int slots = 60;
    var totals = new Dictionary<string, Totals>();
    var sessions = 0;
    for (var d = 0; d < days; d++)
    {
        var noon = new DateTimeOffset(2026, 11, 2, 12, 0, 0, TimeSpan.Zero).AddDays(d);
        var plugIns = Calderbrook.Day(noon, seed + d, busy);
        sessions += plugIns.Count;
        FlexEvent[] events = flex ? [new FlexEvent($"dno-{d}", noon.AddHours(4.5), noon.AddHours(6.5), 120, 600m)] : [];
        var problem = Calderbrook.Problem(noon, slots, plugIns, seed + d, events, carbon);
        var (_, flexSlots) = Headroom.Build(problem.Site, noon, SyntheticMarket.BaseLoadKw(noon, slots, Calderbrook.BaseLoadPeakKw, seed + d), events);
        foreach (var strategy in StrategyCatalogue.All)
        {
            var watch = Stopwatch.StartNew();
            var schedule = strategy.Plan(problem);
            watch.Stop();
            var r = ScheduleReport.From(schedule, flexSlots);
            if (!totals.TryGetValue(strategy.Name, out var t))
            {
                t = totals[strategy.Name] = new Totals();
            }

            t.Add(r, watch.Elapsed.TotalMilliseconds, flex ? events.Sum(e => e.PoundsPerMwh) / events.Length : 0m);
        }
    }

    Console.WriteLine(string.Create(culture, $"Calderbrook Depot, {days} days, {sessions} sessions (seed {seed}, busyness {busy:F2}, carbon {carbon}p/kg{(flex ? ", DNO turn-down 16:30-18:30 to 120 kW" : "")})"));
    Console.WriteLine();
    Console.WriteLine("| Strategy | Delivered MWh | Unmet kWh | Cost £ | p/kWh | CO2 t | Peak kW | Limit breaches | Fleet full % | Floors met % | Flex £ | ms/plan |");
    Console.WriteLine("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|");
    foreach (var (name, t) in totals)
    {
        Console.WriteLine(string.Create(culture,
            $"| {name} | {t.Delivered / 1000:F2} | {t.Unmet:F0} | {t.Cost:N0} | {(t.Delivered == 0 ? 0 : t.Cost * 100 / (decimal)t.Delivered):F2} | {t.Carbon / 1000:F2} | {t.Peak:F0} | {t.Breaches} | {t.Fleet / days:F1} | {t.Floors / days:F1} | {t.FlexPounds:N0} | {t.Ms / days:F1} |"));
    }
}

void Bench(int repeats)
{
    Console.WriteLine("| Sessions | Slots | least-laxity ms | optimal ms | optimal augmentations | optimal saving vs least-laxity |");
    Console.WriteLine("|---:|---:|---:|---:|---:|---:|");
    foreach (var (busy, slots) in new[] { (1.0, 60), (2.0, 60), (4.0, 60), (4.0, 120), (8.0, 120) })
    {
        var noon = new DateTimeOffset(2026, 11, 2, 12, 0, 0, TimeSpan.Zero);
        var plugIns = Calderbrook.Day(noon, 1, busy);
        if (busy > 1)
        {
            // Scale the depot up too: more vans and staff spread across extra copies of the site's chargers.
            plugIns = Enumerable.Range(0, (int)busy).SelectMany(k => Calderbrook.Day(noon, 100 + k, 1.0).Select(p => p with { Id = $"{p.Id}-{k}" })).ToList();
        }

        var problem = Calderbrook.Problem(noon, slots, plugIns, 1) with
        {
            Site = Calderbrook.Site with
            {
                ImportCapacityKw = Calderbrook.Site.ImportCapacityKw * busy,
                Feeders = Calderbrook.Site.Feeders.Select(f => f with { CapacityKw = f.CapacityKw * busy }).ToList(),
            },
        };
        problem = problem with { SiteHeadroomKw = problem.SiteHeadroomKw.Select(h => h * busy).ToList() };
        var greedy = new LeastLaxityStrategy();
        var optimal = new OptimalFlowStrategy();
        var gMs = Time(() => greedy.Plan(problem), repeats);
        var oMs = Time(() => optimal.Plan(problem), repeats);
        var g = ScheduleReport.From(greedy.Plan(problem));
        var o = ScheduleReport.From(optimal.Plan(problem));
        var saving = g.CostPounds == 0 ? 0 : (g.CostPounds - o.CostPounds) / g.CostPounds * 100;
        Console.WriteLine(string.Create(culture, $"| {problem.Sessions.Count} | {slots} | {gMs:F2} | {oMs:F2} | {optimal.LastAugmentations} | {saving:F1}% |"));
    }
}

static double Time(Func<Schedule> plan, int repeats)
{
    plan();
    var samples = new List<double>();
    for (var i = 0; i < repeats; i++)
    {
        var watch = Stopwatch.StartNew();
        plan();
        samples.Add(watch.Elapsed.TotalMilliseconds);
    }

    samples.Sort();
    return samples[samples.Count / 2];
}

internal sealed class Totals
{
    public double Delivered { get; private set; }

    public double Unmet { get; private set; }

    public decimal Cost { get; private set; }

    public double Carbon { get; private set; }

    public double Peak { get; private set; }

    public int Breaches { get; private set; }

    public double Fleet { get; private set; }

    public double Floors { get; private set; }

    public decimal FlexPounds { get; private set; }

    public double Ms { get; private set; }

    public void Add(ScheduleReport r, double ms, decimal flexRate)
    {
        Delivered += r.DeliveredKwh;
        Unmet += r.UnmetKwh;
        Cost += r.CostPounds;
        Carbon += r.CarbonKg;
        Peak = Math.Max(Peak, r.PeakSiteKw);
        Breaches += r.CapacityBreaches;
        Fleet += r.FleetFullyChargedPercent;
        Floors += r.FloorsMetPercent;
        FlexPounds += (decimal)r.FlexTurnDownKwh / 1000m * flexRate;
        Ms += ms;
    }
}

internal sealed class Args(Dictionary<string, string?> values)
{
    public static Args Parse(IEnumerable<string> args)
    {
        var values = new Dictionary<string, string?>(StringComparer.Ordinal);
        string? key = null;
        foreach (var a in args)
        {
            if (a.StartsWith("--", StringComparison.Ordinal))
            {
                key = a[2..];
                values[key] = null;
            }
            else if (key is not null)
            {
                values[key] = a;
                key = null;
            }
        }

        return new Args(values);
    }

    public bool Flag(string name) => values.ContainsKey(name);

    public int Int(string name, int fallback) => values.TryGetValue(name, out var v) && v is not null ? int.Parse(v, CultureInfo.InvariantCulture) : fallback;

    public double Double(string name, double fallback) => values.TryGetValue(name, out var v) && v is not null ? double.Parse(v, CultureInfo.InvariantCulture) : fallback;

    public decimal Decimal(string name, decimal fallback) => values.TryGetValue(name, out var v) && v is not null ? decimal.Parse(v, CultureInfo.InvariantCulture) : fallback;
}
