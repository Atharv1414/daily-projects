using System.Diagnostics;
using System.Globalization;
using System.Text.Json;
using Timetabling.Domain;

// timetable demo [--forms 6] [--seed 42] [--iterations 400000]
// timetable bench
// timetable export <file> [--forms 6]
var command = args.Length > 0 ? args[0] : "demo";
var forms = Option("--forms", 6);
var seed = Option("--seed", 42);
var iterations = Option("--iterations", 2_000_000);
var t0 = Option("--t0", 8);

try
{
    switch (command)
    {
        case "demo":
            Demo();
            break;
        case "bench":
            Bench();
            break;
        case "export":
            var path = args.Length > 1 ? args[1] : "school.json";
            File.WriteAllText(path, JsonSerializer.Serialize(SchoolGenerator.Generate(seed, forms), Json.Options));
            Console.WriteLine($"wrote {path}");
            break;
        default:
            Console.Error.WriteLine("usage: timetable demo|bench|export [--forms N] [--seed N] [--iterations N]");
            return 2;
    }
}
catch (ProblemException e)
{
    Console.Error.WriteLine(e.Message);
    foreach (var error in e.Errors.Take(20))
    {
        Console.Error.WriteLine("  " + error);
    }

    return 1;
}

return 0;

void Demo()
{
    var problem = SchoolGenerator.Generate(seed, forms);
    var lessons = problem.Activities.Sum(a => a.Length * a.Groups.Count);
    Console.WriteLine($"{problem.Name}: {problem.Groups.Count} groups, {problem.Teachers.Count(t => !t.CoverSupervisor)} teachers, " +
        $"{problem.Rooms.Count} rooms, {problem.Activities.Count} activities ({problem.Activities.Sum(a => a.Sessions.Count * a.Length)} teacher-periods, {lessons} group-periods)");

    var greedy = Solver.Solve(problem, new SolverOptions { Seed = seed, Iterations = 0 });
    Report("Greedy construction only", greedy);
    var annealed = Solver.Solve(problem, new SolverOptions { Seed = seed, Iterations = iterations, StartTemperature = t0 });
    Report("Construction + simulated annealing", annealed);

    // Mid-year change: a Maths teacher drops Friday afternoons. Repair from the published timetable vs start again.
    var teacher = problem.Teachers.First(t => !t.CoverSupervisor && t.Unavailable.Count == 0 && t.Id.StartsWith("MAT", StringComparison.Ordinal));
    var changed = problem with { Teachers = [.. problem.Teachers.Select(t => t.Id == teacher.Id ? t with { Unavailable = [28, 29] } : t)] };
    var repaired = Solver.Solve(changed, new SolverOptions { Seed = seed, Iterations = iterations, StartTemperature = t0 }, annealed.Timetable.Placements);
    var fresh = Solver.Solve(changed, new SolverOptions { Seed = seed + 1, Iterations = iterations, StartTemperature = t0 });
    Console.WriteLine();
    Console.WriteLine($"{teacher.Id} stops working Friday afternoons:");
    Console.WriteLine($"  repair from current timetable  moved {TimetableViews.Diff(annealed.Timetable, repaired.Timetable).Count,4} of {problem.Activities.Count} activities, unplaced {repaired.Stats.Unplaced}, soft penalty {repaired.Timetable.Cost.Total - repaired.Timetable.Cost.Unplaced - repaired.Timetable.Cost.Moved}");
    Console.WriteLine($"  solve again from scratch       moved {TimetableViews.Diff(annealed.Timetable, fresh.Timetable).Count,4} of {problem.Activities.Count} activities, unplaced {fresh.Stats.Unplaced}, soft penalty {fresh.Timetable.Cost.Total - fresh.Timetable.Cost.Unplaced}");

    var group = problem.Groups[0].Id;
    Console.WriteLine();
    Console.WriteLine(TimetableViews.RenderGroup(problem, annealed.Timetable, group));

    var absent = problem.Activities.First(a => a.Groups.Count == 1).Sessions[0].TeacherId;
    var plan = CoverPlanner.Plan(problem, annealed.Timetable, [absent], day: 2, new Dictionary<string, int>(StringComparer.Ordinal));
    Console.WriteLine($"Cover for {absent} on Wednesday: {plan.Assignments.Count} lessons, cost {plan.Cost}");
    foreach (var item in plan.Assignments)
    {
        Console.WriteLine($"  {problem.Week.Label(item.Start)}  {item.ActivityId,-14} -> {item.CoverId ?? "SUPPLY",-6} ({item.Kind})");
    }
}

void Report(string title, SolveResult result)
{
    var c = result.Timetable.Cost;
    Console.WriteLine();
    Console.WriteLine($"{title}");
    Console.WriteLine($"  unplaced activities   {result.Stats.Unplaced}");
    Console.WriteLine($"  soft penalty          {c.Total - c.Unplaced}  (same subject twice a day {c.SameSubjectSameDay}, teacher gaps {c.TeacherGaps}, over daily max {c.OverDailyMax}, core after lunch {c.CoreInAfternoon}, room changes {c.RoomChanges})");
    Console.WriteLine($"  iterations            {result.Stats.Iterations:N0} ({result.Stats.Accepted:N0} accepted, {result.Stats.Ejections:N0} ejections)");
    Console.WriteLine($"  time                  {result.Stats.Elapsed.TotalSeconds:F2} s");
    var missing = result.Timetable.Placements.Where(p => !p.IsPlaced).Select(p => p.ActivityId).ToList();
    if (missing.Count > 0)
    {
        Console.WriteLine($"  not placed            {string.Join(", ", missing.Take(12))}{(missing.Count > 12 ? ", ..." : string.Empty)}");
    }
}

void Bench()
{
    Console.WriteLine("| Forms | Activities | Method | Unplaced | Soft penalty | Time (s) |");
    Console.WriteLine("|---:|---:|---|---:|---:|---:|");
    foreach (var f in new[] { 4, 6, 8 })
    {
        foreach (var s in new[] { 1, 2, 3 })
        {
            var problem = SchoolGenerator.Generate(s, f);
            foreach (var (name, its) in new[] { ("greedy", 0L), ("annealing", (long)iterations) })
            {
                var clock = Stopwatch.StartNew();
                var r = Solver.Solve(problem, new SolverOptions { Seed = s, Iterations = its });
                var soft = r.Timetable.Cost.Total - r.Timetable.Cost.Unplaced;
                Console.WriteLine(string.Create(CultureInfo.InvariantCulture,
                    $"| {f} (seed {s}) | {problem.Activities.Count} | {name} | {r.Stats.Unplaced} | {soft} | {clock.Elapsed.TotalSeconds:F2} |"));
            }
        }
    }
}

int Option(string name, int fallback)
{
    var k = Array.IndexOf(args, name);
    return k >= 0 && k + 1 < args.Length ? int.Parse(args[k + 1], CultureInfo.InvariantCulture) : fallback;
}

internal static class Json
{
    public static readonly JsonSerializerOptions Options = new(JsonSerializerDefaults.Web) { WriteIndented = true };
}
