using System.Diagnostics;
using System.Globalization;
using Safeguarding.Application;
using Safeguarding.Application.Services;
using Safeguarding.Cli.Simulation;
using Safeguarding.Domain;
using Safeguarding.Domain.Matching;

CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
try
{
    return args.FirstOrDefault() switch
    {
        "rehearse" => Rehearse(new Options(args)),
        "compare" => Compare(new Options(args)),
        "files" => WriteFiles(new Options(args)),
        "bench" => Bench(new Options(args)),
        _ => Usage(),
    };
}
catch (SafeguardingException e)
{
    Console.Error.WriteLine(e.Message);
    return 1;
}

static int Usage()
{
    Console.WriteLine(
        """
        safeguard rehearse [--days 60] [--seed 7] [--report 2026-09-30]   play a stretch of days and mark the matches
        safeguard compare  [--days 60] [--seeds 5]                        careful matching against first-that-adds-up
        safeguard files    [--days 2]  [--seed 7] [--out samples]         write the simulated files, to feed the API
        safeguard bench    [--days 20] [--scale 20]                       time the daily run at a larger volume
        """);
    return 2;
}

static int Rehearse(Options options)
{
    using var scratch = new ScratchDatabase();
    var rehearsal = new Rehearsal(scratch.Path, MatchingOptions.Default, options.Number("seed", 7));
    var result = rehearsal.Play(options.Start, options.Number("days", 60));

    Console.WriteLine($"{"day",-11}{"owed",14}{"can count on",14}{"surplus",13}{"overdrawn",11}{"open",6}");
    foreach (var run in result.Runs.TakeLast(10))
    {
        var p = run.Position;
        var open = rehearsal.Reconciliation.Breaks(run.Day, null, 0, 1, 1).Total;
        Console.WriteLine(
            $"{run.Day,-11:yyyy-MM-dd}{Pounds(p.Requirement.Owed),14}{Pounds(p.Resource),14}{Pounds(p.Surplus),13}{Pounds(p.Requirement.Overdrawn),11}{open,6}");
    }

    var hidden = result.Runs.Count(r => r.Position.Shortfall > 0 && r.Position.Resource >= r.Position.Requirement.NettedTotal);
    var naive = result.Runs.Count(r => r.Position.Shortfall > 0 && r.Position.BankBalance >= r.Position.Requirement.NettedTotal);
    Console.WriteLine();
    Console.WriteLine($"{result.Runs.Count} days, {result.BankLines:N0} bank lines, proof held on every day");
    Console.WriteLine($"days with a shortfall: {result.Runs.Count(r => r.Position.Shortfall > 0)}, worst {Pounds(result.Runs.Max(r => r.Position.Shortfall))}");
    Console.WriteLine($"  of which hidden if overdrawn customers were netted off:       {hidden}");
    Console.WriteLine($"  of which hidden by just comparing the bank balance and total: {naive}");
    Console.WriteLine();
    PrintScores(result);
    Console.WriteLine();
    Console.WriteLine("breaks raised: " + string.Join(", ", result.BreaksRaised.OrderBy(b => b.Key).Select(b => $"{b.Key} {b.Value}")));
    Console.WriteLine($"time per daily run: {result.TimeInRuns.TotalMilliseconds / result.Runs.Count:0.0} ms");

    if (options.Text("report") is { } text)
    {
        var day = DateOnly.ParseExact(text, "yyyy-MM-dd", CultureInfo.InvariantCulture);
        var service = rehearsal.Reconciliation;
        var (items, total) = service.Breaks(day, null, 0, 1, 25);
        Console.WriteLine();
        Console.WriteLine(DayReport.Markdown(service.Get(day), service.MatchesByRule(day), items, total));
    }
    return 0;
}

static void PrintScores(RehearsalResult result)
{
    Console.WriteLine($"{"rule",-22}{"matches",9}{"wrong",8}");
    foreach (var score in result.Scores)
    {
        Console.WriteLine($"{score.Rule,-22}{score.Matches,9:N0}{score.Wrong,8:N0}");
    }
    Console.WriteLine($"{"by hand",-22}{result.MatchedByHand,9:N0}");
}

static int Compare(Options options)
{
    var seeds = options.Number("seeds", 5);
    var days = options.Number("days", 60);
    Console.WriteLine($"{days} days x {seeds} seeds. Settlement lines only: rules that use amounts alone.");
    Console.WriteLine($"{"policy",-30}{"accepted",10}{"wrong",8}{"wrong %",9}{"by hand",9}");
    foreach (var (name, policy) in new[]
    {
        ("refuse weak evidence", MatchingOptions.Default),
        ("take the first that adds up", MatchingOptions.Default with { RefuseWeakEvidence = false }),
    })
    {
        int accepted = 0, wrong = 0, byHand = 0;
        for (var seed = 1; seed <= seeds; seed++)
        {
            using var scratch = new ScratchDatabase();
            var result = new Rehearsal(scratch.Path, policy, seed).Play(options.Start, days);
            var combined = result.Scores.Where(
                s => s.Rule is MatchRule.CutOffWindow or MatchRule.CutOffWindowLessOne or MatchRule.SubsetSum).ToList();
            accepted += combined.Sum(s => s.Matches);
            wrong += combined.Sum(s => s.Wrong);
            byHand += result.MatchedByHand;
        }
        Console.WriteLine($"{name,-30}{accepted,10:N0}{wrong,8:N0}{100.0 * wrong / accepted,8:0.0}%{byHand,9:N0}");
    }
    return 0;
}

static int WriteFiles(Options options)
{
    var folder = options.Text("out") ?? "samples";
    Directory.CreateDirectory(folder);
    var calendar = new UkCalendar();
    var firm = new SimulatedFirm(options.Number("seed", 7), calendar);
    var day = options.Start;
    for (var i = 0; i < options.Number("days", 2); i++, day = calendar.Next(day))
    {
        var files = firm.Next(day, 0);
        File.WriteAllBytes(Path.Combine(folder, $"{day:yyyy-MM-dd}-cashbook.csv"), files.Cashbook);
        File.WriteAllBytes(Path.Combine(folder, $"{day:yyyy-MM-dd}-ledger.csv"), files.Ledger);
        File.WriteAllBytes(Path.Combine(folder, $"{day:yyyy-MM-dd}-payments.xml"), files.Statements[0]);
        File.WriteAllBytes(Path.Combine(folder, $"{day:yyyy-MM-dd}-cards.xml"), files.Statements[1]);
        Console.WriteLine($"wrote four files for {day:yyyy-MM-dd}");
    }
    return 0;
}

static int Bench(Options options)
{
    using var scratch = new ScratchDatabase();
    var total = Stopwatch.StartNew();
    var result = new Rehearsal(scratch.Path, MatchingOptions.Default, 7, options.Number("scale", 20))
        .Play(options.Start, options.Number("days", 20));
    Console.WriteLine(
        $"{result.BankLines:N0} bank lines over {result.Runs.Count} days: {result.TimeInRuns.TotalMilliseconds / result.Runs.Count:0} ms per daily run, {total.Elapsed.TotalSeconds:0.0} s in all with imports");

    var random = new Random(7);
    foreach (var n in new[] { 10, 20, 30 })
    {
        var amounts = Enumerable.Range(0, n).Select(_ => (long)random.Next(1_000, 9_000)).ToArray();
        var target = amounts.Where((_, i) => i % 2 == 0).Sum();
        var timer = Stopwatch.StartNew();
        const int rounds = 50;
        for (var i = 0; i < rounds; i++)
        {
            SubsetSum.Find(amounts, target);
        }
        Console.WriteLine($"subset search over {n} receipts: {timer.Elapsed.TotalMilliseconds / rounds:0.00} ms");
    }
    return 0;
}

static string Pounds(long pence) => DayReport.Pounds(pence);

internal sealed class Options(string[] args)
{
    public DateOnly Start { get; } = new(2026, 7, 1);

    public string? Text(string name)
    {
        var index = Array.IndexOf(args, $"--{name}");
        return index >= 0 && index + 1 < args.Length ? args[index + 1] : null;
    }

    public int Number(string name, int otherwise) => Text(name) is not { } text ? otherwise
        : int.TryParse(text, NumberStyles.None, CultureInfo.InvariantCulture, out var n) && n > 0 ? n
        : throw SafeguardingException.Invalid($"--{name} needs a whole number above zero.");
}

internal sealed class ScratchDatabase : IDisposable
{
    private readonly DirectoryInfo _folder = Directory.CreateTempSubdirectory("safeguard");

    public string Path => System.IO.Path.Combine(_folder.FullName, "rehearsal.db");

    public void Dispose()
    {
        Microsoft.Data.Sqlite.SqliteConnection.ClearAllPools();
        _folder.Delete(recursive: true);
    }
}
