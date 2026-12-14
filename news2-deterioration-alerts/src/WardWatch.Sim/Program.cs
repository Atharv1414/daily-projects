using System.Diagnostics;
using System.Globalization;
using WardWatch.Domain;

// wardsim compare [--seed N] [--days N] [--beds N]   replay one synthetic ward under each alerting policy
// wardsim bench                                       scoring and engine throughput
var command = args.Length > 0 ? args[0] : "compare";
var seed = Arg("--seed", 2026);
var days = Arg("--days", 28);
var beds = Arg("--beds", 28);

switch (command)
{
    case "compare":
        Compare();
        break;
    case "bench":
        Bench();
        break;
    default:
        Console.Error.WriteLine("usage: wardsim compare|bench [--seed N] [--days N] [--beds N]");
        return 2;
}

return 0;

void Compare()
{
    var admissions = WardSimulation.Admissions(seed, beds, days);
    var deteriorating = admissions.Count(a => a.Event is not null);
    Console.WriteLine(Inv($"Synthetic acute medical ward: {beds} beds, {days} days, seed {seed}"));
    Console.WriteLine(Inv($"{admissions.Count} admissions, {admissions.Count(a => a.Copd)} with COPD, {deteriorating} deteriorate to an unplanned critical-care transfer"));
    Console.WriteLine();
    Console.WriteLine("| Policy | Caught >=30 min early | Median lead (h) | Clinical alerts / 100 bed-days | Alerts not followed by an event in 24 h | Obs sets / bed-day | Escalations |");
    Console.WriteLine("|---|---:|---:|---:|---:|---:|---:|");
    foreach (var policy in WardSimulation.Policies)
    {
        var r = WardSimulation.Run(policy, admissions, seed, days);
        Console.WriteLine(Inv($"| {r.Policy} | {r.Detected}/{r.Events} ({(double)r.Detected / Math.Max(1, r.Events):P0}) | {r.MedianLeadHours:0.0} | {r.ClinicalAlertsPer100BedDays:0.0} | {r.FalseAlertShare:P0} | {r.SetsPerBedDay:0.0} | {r.Escalations} |"));
    }
}

void Bench()
{
    var rng = new Random(seed);
    var sets = Enumerable.Range(0, 1_000_000).Select(_ => new Vitals(
        rng.Next(6, 35), rng.Next(80, 101), rng.NextDouble() < 0.2, rng.Next(70, 230), rng.Next(35, 150),
        rng.NextDouble() < 0.05 ? Consciousness.NewConfusion : Consciousness.Alert, 34.5m + (rng.Next(0, 60) / 10m))).ToArray();

    var sw = Stopwatch.StartNew();
    long checksum = 0;
    for (var round = 0; round < 3; round++)
    {
        foreach (var v in sets)
        {
            checksum += News2.Score(v, Spo2Scale.Scale1).Total;
        }
    }

    sw.Stop();
    Console.WriteLine(Inv($"News2.Score: {3_000_000 / sw.Elapsed.TotalSeconds / 1e6:0.00} M sets/s (checksum {checksum})"));

    var engine = new WardEngine(EngineSettings.Default);
    var now = WardSimulation.Start;
    for (var i = 0; i < 2000; i++)
    {
        engine.Admit(Inv($"P{i}"), Inv($"W{i / 30}"), Inv($"B{i % 30}"), "XX", Spo2Scale.Scale1, now);
    }

    sw.Restart();
    const int records = 400_000;
    for (var i = 0; i < records; i++)
    {
        now += TimeSpan.FromMilliseconds(500);
        engine.Record(new Observation(Inv($"m{i}"), Inv($"P{i % 2000}"), now, sets[i], "bench"), now);
        if (i % 2000 == 0)
        {
            engine.Tick(now);
        }
    }

    sw.Stop();
    Console.WriteLine(Inv($"WardEngine.Record (2,000 patients, alerts + ticks): {records / sw.Elapsed.TotalSeconds:N0} sets/s, {sw.Elapsed.TotalMicroseconds / records:0.00} µs each"));
}

int Arg(string name, int fallback)
{
    var i = Array.IndexOf(args, name);
    return i >= 0 && i + 1 < args.Length ? int.Parse(args[i + 1], CultureInfo.InvariantCulture) : fallback;
}

static string Inv(FormattableString s) => s.ToString(CultureInfo.InvariantCulture);
