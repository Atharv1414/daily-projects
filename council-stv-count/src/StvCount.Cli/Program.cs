using System.Globalization;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging.Abstractions;
using StvCount.Application;
using StvCount.Application.Persistence;
using StvCount.Cli;
using StvCount.Domain;

const string usage = """
    stvcount count <file.blt> [--lot <candidate number>]...   count a file, stage by stage
    stvcount generate <file.blt> [--voters N] [--candidates N] [--seats N] [--seed N]
    stvcount night [--voters N] [--seed N]                    a whole count: scan, adjudicate, count, declare
    stvcount compare [--elections N] [--voters N]             statutory count vs Meek vs first preferences
    stvcount sensitivity [--wards N] [--trials N] [--voters N]
    stvcount bench
    """;

try
{
    return args switch
    {
        ["count", var path, ..] => CountFile(path),
        ["generate", var path, ..] => Generate(path),
        ["night", ..] => Night(),
        ["compare", ..] => Do(() => Experiments.Compare(Console.Out, Option("--elections", 1_000), Option("--voters", 4_000))),
        ["sensitivity", ..] => Do(() => Experiments.Sensitivity(
            Console.Out, Option("--wards", 100), Option("--trials", 20), Option("--voters", 4_000))),
        ["bench"] => Do(() => Experiments.Bench(Console.Out)),
        _ => Fail(usage),
    };
}
catch (Exception e) when (e is FormatException or IOException or ArgumentException or CountingException)
{
    return Fail(e.Message);
}

int CountFile(string path)
{
    var election = BltFile.Read(File.ReadAllText(path));
    var answers = new Queue<int>(args.Select((a, i) => (a, i)).Where(x => x.a == "--lot").Select(x => Number(x.i + 1) - 1));
    var lots = new List<DrawnLot>();
    var record = StatutoryCounter.Count(election.Profile, election.Seats, lots);
    while (record.Pending is { } pending && answers.TryDequeue(out var chosen))
    {
        if (!pending.Tied.Contains(chosen))
        {
            return Fail($"Candidate {chosen + 1} is not in the tie at stage {pending.Stage}.");
        }

        lots.Add(new(pending.Stage, pending.Purpose, pending.Tied, chosen));
        record = StatutoryCounter.Count(election.Profile, election.Seats, lots);
    }

    Table.Print(Console.Out, election.Title, election.Candidates, record);
    if (!record.IsComplete)
    {
        return 3;
    }

    var problems = CountVerifier.Check(election.Profile, record);
    Console.WriteLine(problems.IsEmpty ? "Independent check: agrees with every stage." : $"Independent check FAILED: {problems[0]}");
    return problems.IsEmpty ? 0 : 1;
}

int Generate(string path)
{
    var candidates = Option("--candidates", 8);
    var ward = new WardSimulator(Option("--seed", 2027)).Ward(candidates, Option("--voters", 5_000));
    File.WriteAllText(path, BltFile.Write(new(
        "Strathlorne Council: Glenmarrow and Pier", Option("--seats", 4), ward.Candidates, Experiments.Profile(candidates, ward.Rankings))));
    Console.WriteLine($"Wrote {path}");
    return 0;
}

int Night()
{
    var path = Path.Combine(Path.GetTempPath(), $"stvcount-{Guid.NewGuid():N}.db");
    try
    {
        var database = new Database(path);
        database.Migrate();
        CountNight.Run(Console.Out, database, Option("--voters", 5_000), Option("--seed", 2027));
        return 0;
    }
    finally
    {
        SqliteConnection.ClearAllPools();
        File.Delete(path);
    }
}

int Option(string name, int fallback)
{
    var at = Array.IndexOf(args, name);
    return at < 0 ? fallback : Number(at + 1);
}

int Number(int at) =>
    at < args.Length && int.TryParse(args[at], NumberStyles.None, CultureInfo.InvariantCulture, out var n) && n > 0
        ? n
        : throw new ArgumentException($"{args[at - 1]} needs a whole number above 0.");

static int Do(Action action)
{
    action();
    return 0;
}

static int Fail(string message)
{
    Console.Error.WriteLine(message);
    return 2;
}

internal static class CountNight
{
    private const int BatchSize = 250;

    /// <summary>Plays a whole count through the same services that the API uses.</summary>
    public static void Run(TextWriter output, Database database, int voters, int seed)
    {
        var clock = TimeProvider.System;
        var contests = new ContestService(database, clock);
        var adjudication = new Adjudication(database, clock);
        var counting = new Counting(database, clock, NullLogger<Counting>.Instance);
        var intake = new BatchIntake(database, clock);
        var simulator = new WardSimulator(seed);
        var (candidates, rankings) = simulator.Ward(8, voters);
        var papers = simulator.Scan(rankings, 8, mistakeRate: 0.015).ToArray();

        var contest = contests.Create("Returning officer", new("Strathlorne Council", "Glenmarrow and Pier", 4, voters, candidates));
        var doubtful = 0;
        foreach (var (number, batch) in papers.Chunk(BatchSize).Index())
        {
            doubtful += intake.Receive("Scanner 1", contest.Id, new(number + 1, batch.Length, [.. batch])).Doubtful;
        }

        output.WriteLine(string.Create(CultureInfo.InvariantCulture, $"Scanned {papers.Length:N0} papers, {doubtful} doubtful."));
        var truth = papers.Zip(rankings).ToDictionary(p => p.First.PaperNumber, p => p.Second);
        var escalated = 0;
        foreach (var paper in adjudication.Queue(contest.Id, "Morag", isReturningOfficer: false, int.MaxValue))
        {
            var lenient = Judge(paper, truth[paper.PaperNumber], acceptsCrosses: true);
            var strict = Judge(paper, truth[paper.PaperNumber], acceptsCrosses: paper.PaperNumber[^1] < '5');
            adjudication.Rule("Morag", false, contest.Id, paper.PaperNumber, lenient);
            if (adjudication.Rule("Callum", false, contest.Id, paper.PaperNumber, strict) == RulingOutcome.Escalated)
            {
                escalated++;
                adjudication.Rule("Returning officer", true, contest.Id, paper.PaperNumber, lenient);
            }
        }

        var progress = contests.GetProgress(contest.Id);
        output.WriteLine($"Adjudicated {doubtful}: {escalated} went to the returning officer, {progress.Rejected} rejected.");
        var run = counting.Count("Returning officer", contest.Id);
        while (run.Record.Pending is { } lot)
        {
            run = counting.RecordLot("Returning officer", contest.Id, lot.Tied[0]);
        }

        var declared = counting.Declare("Returning officer", contest.Id);
        output.WriteLine();
        Table.Print(output, $"{contest.Council}: {contest.Ward}", candidates, declared.Run.Record);
        output.WriteLine($"Rejected papers: {string.Join(", ", declared.Rejected.Select(r => $"{r.Ground} {r.Papers}"))}");
        var audit = new AuditLog(database);
        output.WriteLine($"Audit log: {audit.Entries(contest.Id).Count} entries, chain {(audit.FirstBrokenEntry(contest.Id) is null ? "intact" : "BROKEN")}");
    }

    private static Ruling Judge(DoubtfulPaper paper, System.Collections.Immutable.ImmutableArray<int> truth, bool acceptsCrosses) => paper.ProposedGround switch
    {
        RejectionGround.UnmarkedOrUncertain when paper.Marks.Contains("X") && acceptsCrosses => new([paper.Marks.IndexOf("X")], null),
        RejectionGround.UnmarkedOrUncertain when paper.Reason.StartsWith("Scanner confidence", StringComparison.Ordinal) => new(truth, null),
        _ => new(null, paper.ProposedGround),
    };
}
