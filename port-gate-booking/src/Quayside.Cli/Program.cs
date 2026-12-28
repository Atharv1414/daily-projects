using System.Diagnostics;
using System.Globalization;
using Quayside.Cli;
using Quayside.Gate;
using Quayside.Raft;
using Quayside.Server;
using Quayside.Simulation;

int Number(int position, int fallback) =>
    args.Length > position && int.TryParse(args[position], CultureInfo.InvariantCulture, out int value) ? value : fallback;

switch (args.FirstOrDefault())
{
    case "simulate":
        return Simulate(Number(1, 5_000));
    case "bugs":
        return Bugs(Number(1, 40_000));
    case "replay":
        return Replay(Number(1, 1), Enum.TryParse(args.ElementAtOrDefault(2), out PlantedBug bug) ? bug : PlantedBug.None);
    case "demo":
        await DemoAsync();
        return 0;
    case "bench":
        await BenchAsync(Number(1, 5_000));
        return 0;
    default:
        Console.WriteLine("""
            quayside demo              three servers, one killed while lorries are being booked
            quayside simulate [runs]   the real code under crashes, splits and a bad network
            quayside bugs [runs]       the same with one mistake planted at a time
            quayside replay seed [bug] one run in detail
            quayside bench [bookings]  speed over HTTP, and the length of an outage
            """);
        return args.Length == 0 ? 0 : 1;
}

static int Simulate(int runs)
{
    SurveyResult s = Hunt.Survey(runs);
    Console.WriteLine($"{s.Runs:N0} runs in {s.Elapsed.TotalSeconds:F1} s");
    Console.WriteLine($"  {s.Totals.Crashes,12:N0} crashes and power cuts");
    Console.WriteLine($"  {s.Totals.NetworkSplits,12:N0} network splits");
    Console.WriteLine($"  {s.Totals.MessagesLost,12:N0} of {s.Totals.MessagesSent:N0} messages lost");
    Console.WriteLine($"  {s.Totals.Elections,12:N0} leaders elected");
    Console.WriteLine($"  {s.Totals.Snapshots,12:N0} snapshots");
    Console.WriteLine($"  {s.Operations,12:N0} client requests checked, {s.Totals.Unanswered:N0} never answered");
    Console.WriteLine($"{s.Failures.Count} runs broke a promise");
    foreach (RunResult failure in s.Failures.Take(10))
    {
        Console.WriteLine($"  seed {failure.Seed}: {failure.Finding!.Check}, {failure.Finding.Detail}");
    }

    return s.Failures.Count == 0 ? 0 : 1;
}

static int Bugs(int runs)
{
    bool allFound = true;
    Console.WriteLine($"{"planted mistake",-28}{"found in run",14}  how it showed");
    foreach (PlantedBug bug in Enum.GetValues<PlantedBug>().Where(b => b != PlantedBug.None))
    {
        HuntResult hunt = Hunt.Find(bug, runs);
        allFound &= hunt.First is not null;
        Console.WriteLine($"{bug,-28}{(hunt.First is null ? "not found" : $"{hunt.Runs:N0}"),14}  {hunt.First?.Finding!.Check}: {hunt.First?.Finding!.Detail}");
    }

    return allFound ? 0 : 1;
}

static int Replay(int seed, PlantedBug bug)
{
    RunResult run = World.Run(seed, bug);
    Console.WriteLine($"seed {run.Seed}, {bug}: {run.Counts}");
    foreach (Operation operation in run.History)
    {
        Console.WriteLine($"  {operation}");
    }

    Console.WriteLine(run.Finding is null ? "all promises kept" : $"{run.Finding.AtMilliseconds} ms, {run.Finding.Check}: {run.Finding.Detail}");
    return run.Finding is null ? 0 : 1;
}

static async Task DemoAsync()
{
    await using LocalCluster cluster = await LocalCluster.StartAsync();
    DateTimeOffset slot = LocalCluster.Tomorrow(9);
    await cluster.OpenSlotAsync(slot, 20);
    await PutRulesAsync(cluster);
    int leader = await cluster.LeaderAsync();
    Console.WriteLine($"Three servers are up and server {leader} leads. Tomorrow 09:00 has room for 20 lorries.");

    int accepted = 0;
    int full = 0;
    var clock = Stopwatch.StartNew();
    Task killer = Task.Run(async () =>
    {
        await Task.Delay(40);
        await cluster.KillAsync(leader);
        Console.WriteLine($"{clock.ElapsedMilliseconds,5} ms  server {leader} is switched off while bookings are arriving");
        int next = await cluster.LeaderAsync();
        Console.WriteLine($"{clock.ElapsedMilliseconds,5} ms  server {next} has taken over");
    });
    await Parallel.ForEachAsync(Enumerable.Range(1, 30), new ParallelOptions { MaxDegreeOfParallelism = 3 }, async (i, _) =>
    {
        await Task.Delay(15, CancellationToken.None);
        using HttpResponseMessage response = await cluster.BookAsync(slot, ContainerNumber.Create("MRRU", i), $"lorry-{i}");
        Interlocked.Increment(ref response.IsSuccessStatusCode ? ref accepted : ref full);
    });
    await killer;
    Console.WriteLine($"{clock.ElapsedMilliseconds,5} ms  30 lorries asked: {accepted} booked, {full} told the hour is full");

    await cluster.StartAsync(leader);
    ServerStatus?[] all = await SettledAsync(cluster);
    Console.WriteLine($"{clock.ElapsedMilliseconds,5} ms  server {leader} is back and has caught up");
    foreach (ServerStatus? status in all)
    {
        Console.WriteLine($"          server {status!.Id}  {status.Role,-8}  entry {status.Applied}  book {status.Digest}");
    }
}

static async Task BenchAsync(int bookings)
{
    await using LocalCluster cluster = await LocalCluster.StartAsync();
    await PutRulesAsync(cluster);
    int leader = await cluster.LeaderAsync();
    DateTimeOffset slot = LocalCluster.Tomorrow(9);
    int serial = 0;
    foreach (int clients in new[] { 1, 16, 128 })
    {
        int count = clients == 1 ? bookings / 10 : bookings;
        slot = slot.AddDays(1);
        int hours = (count / 1_000) + 1; // An hour holds at most 1,000 lorries.
        for (int h = 0; h < hours; h++)
        {
            await cluster.OpenSlotAsync(slot.AddHours(h), 1_000);
        }

        await MeasureAsync($"book, {clients} at once", count, clients, async () =>
        {
            int i = Interlocked.Increment(ref serial);
            using HttpResponseMessage r = await cluster.BookAsync(slot.AddHours(i % hours), ContainerNumber.Create("MRRU", i), $"bench-{i}", to: leader);
            r.EnsureSuccessStatusCode();
        });
        await MeasureAsync($"view slots, {clients} at once", count, clients, async () =>
        {
            using HttpResponseMessage r = await cluster.SendAsync(
                HttpMethod.Get, $"/slots?from={slot:yyyy-MM-ddTHH:mm:ssZ}&to={slot.AddHours(1):yyyy-MM-ddTHH:mm:ssZ}", LocalCluster.Haulier, to: leader);
            r.EnsureSuccessStatusCode();
        });
    }

    List<double> outages = [];
    for (int round = 0; round < 20; round++)
    {
        leader = await cluster.LeaderAsync();
        await SettledAsync(cluster);
        await cluster.KillAsync(leader);
        long start = Stopwatch.GetTimestamp();
        slot = slot.AddHours(1);
        await cluster.OpenSlotAsync(slot, 10);
        outages.Add(Stopwatch.GetElapsedTime(start).TotalMilliseconds);
        await cluster.StartAsync(leader);
    }

    outages.Sort();
    Console.WriteLine($"leader killed 20 times: writes stopped for {outages[10]:F0} ms (median), {outages[^1]:F0} ms (worst)");
}

static async Task MeasureAsync(string name, int count, int clients, Func<Task> request)
{
    double[] times = new double[count];
    var clock = Stopwatch.StartNew();
    await Parallel.ForEachAsync(Enumerable.Range(0, count), new ParallelOptions { MaxDegreeOfParallelism = clients }, async (i, _) =>
    {
        long start = Stopwatch.GetTimestamp();
        await request();
        times[i] = Stopwatch.GetElapsedTime(start).TotalMilliseconds;
    });
    double seconds = clock.Elapsed.TotalSeconds;
    Array.Sort(times);
    Console.WriteLine($"{name,-28}{count / seconds,10:N0} a second   median {times[count / 2],6:F2} ms   99th {times[count * 99 / 100],7:F2} ms");
}

static async Task PutRulesAsync(LocalCluster cluster)
{
    using HttpResponseMessage response = await cluster.SendAsync(
        HttpMethod.Put, "/rules", LocalCluster.Planner, new GateRules { LargestSharePercent = 100 });
    response.EnsureSuccessStatusCode();
}

static async Task<ServerStatus?[]> SettledAsync(LocalCluster cluster)
{
    while (true)
    {
        ServerStatus?[] all = await Task.WhenAll(cluster.Running.Order().Select(cluster.StatusAsync));
        if (all.All(s => s is not null) && all.Select(s => (s!.Applied, s.Digest)).Distinct().Count() == 1)
        {
            return all;
        }

        await Task.Delay(20);
    }
}
