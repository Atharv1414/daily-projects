using System.Diagnostics;
using System.Globalization;
using System.Text.Json;
using Kidney.Application;
using Kidney.Domain;
using Kidney.Optimiser;
using Kidney.Verification;

namespace Kidney.Cli;

public static class Program
{
    public static int Main(string[] args)
    {
        ArgumentNullException.ThrowIfNull(args);
        CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("en-GB");
        return args switch
        {
            [] or ["help"] => Help(),
            ["run", .. var rest] => RunOnce(Number(rest, 7)),
            ["simulate", .. var rest] => Simulate(Number(rest, 40)),
            ["bench"] => Bench(),
            _ => Help(),
        };
    }

    private static int Number(string[] rest, int otherwise) =>
        rest.Length > 0 && int.TryParse(rest[0], CultureInfo.InvariantCulture, out var n) ? n : otherwise;

    private static int Help()
    {
        Console.WriteLine("""
            run [seed]        match one made-up pool, print the plan and check its proof
            simulate [n]      five years of quarterly runs, n times over, three ways of choosing
            bench             time the optimiser and the checker on larger pools
            """);
        return 0;
    }

    private static CompatibilityGraph Pool(int seed, int pairs, int altruists)
    {
        var generator = new PoolGenerator(seed);
        return CompatibilityGraph.Build([.. generator.Pairs(pairs), .. generator.Altruists(altruists)]);
    }

    private static int RunOnce(int seed)
    {
        var graph = Pool(seed, 200, 8);
        var plan = HierarchicalMatcher.Solve(graph, Policy.Uk);
        Console.WriteLine($"Pool      200 pairs, 8 altruistic donors, {graph.MatchCount:N0} possible matches, {plan.Statistics.Options:N0} possible exchanges");
        Console.WriteLine($"Solved    {plan.Statistics.Nodes} relaxed problems, {plan.Statistics.Pivots} pivots, {plan.Statistics.Elapsed.TotalMilliseconds:N0} ms");
        Console.WriteLine();
        foreach (var goal in plan.Certificate!.Goals)
        {
            var shown = goal.Goal == Goal.Score ? $"{goal.Best / (decimal)MatchScore.PerPoint:N3}" : $"{goal.Best}";
            Console.WriteLine($"  {goal.Goal,-16}{shown,12}   proof: {Leaves(goal.Proof)} price list(s)");
        }

        Console.WriteLine();
        foreach (var exchange in plan.Exchanges)
        {
            var names = exchange.Members.Select(m => graph.Participants[m].Id);
            var end = exchange.IsChain ? "waiting list" : graph.Participants[exchange.Members[0]].Id;
            var inside = exchange.Size == 3 ? $"   {exchange.BackArcs} back-up arc(s)" : string.Empty;
            Console.WriteLine($"  {string.Join(" > ", names)} > {end}{inside}");
        }

        var clock = Stopwatch.StartNew();
        var verdict = CertificateChecker.Check(graph, plan.Certificate);
        Console.WriteLine();
        Console.WriteLine($"Checker   {(verdict.Holds ? "proof holds" : "REJECTED: " + verdict.Problem)}, {verdict.Inequalities:N0} inequalities in whole numbers, {clock.ElapsedMilliseconds:N0} ms");
        Console.WriteLine($"Size      {JsonSerializer.SerializeToUtf8Bytes(plan.Certificate).Length / 1024.0:N0} KB as JSON");

        var greedy = GreedyMatcher.Solve(graph);
        var most = HierarchicalMatcher.Solve(graph, Policy.MostTransplants);
        Console.WriteLine();
        Console.WriteLine($"Compare   UK order {plan.Transplants}, most transplants {most.Transplants}, highest score first {greedy.Transplants}");
        return verdict.Holds ? 0 : 1;
    }

    private static int Leaves(ProofNode node) => node is SplitNode split ? Leaves(split.Without) + Leaves(split.With) : 1;

    private static int Simulate(int repeats)
    {
        var settings = new SimulationSettings();
        (string Name, Func<CompatibilityGraph, IReadOnlyList<Exchange>> Choose)[] ways =
        [
            ("uk order", g => HierarchicalMatcher.Solve(g, Policy.Uk).Exchanges),
            ("most transplants", g => HierarchicalMatcher.Solve(g, Policy.MostTransplants).Exchanges),
            ("highest score first", g => GreedyMatcher.Solve(g).Exchanges),
        ];
        var results = new SimulationResult[repeats, ways.Length];
        Parallel.For(0, repeats * ways.Length, new ParallelOptions { MaxDegreeOfParallelism = Math.Max(1, Environment.ProcessorCount - 2) }, job =>
        {
            var (r, w) = Math.DivRem(job, ways.Length);
            results[r, w] = new Simulator(1000 + r, settings).Run(ways[w].Name, ways[w].Choose);
        });

        Console.WriteLine($"{settings.Quarters} quarterly runs, repeated {repeats} times with the same people and the same luck. Averages per five years.");
        Console.WriteLine();
        Console.WriteLine($"{"",-21}{"chosen",9}{"done",9}{"lost",8}{"saved",8}{"hard to match",15}{"three-way",11}");
        for (var w = 0; w < ways.Length; w++)
        {
            SimulationResult[] all = [.. Enumerable.Range(0, repeats).Select(r => results[r, w])];
            Console.WriteLine($"{ways[w].Name,-21}{all.Average(x => x.Identified),9:N1}{all.Average(x => x.Completed),9:N1}{all.Average(x => x.Lost),8:P0}{all.Average(x => x.Saved),8:N1}{all.Average(x => x.HardToMatch),15:N1}{all.Average(x => (double)x.ThreeWays / x.Exchanges),11:P0}");
        }

        Console.WriteLine();
        for (var w = 1; w < ways.Length; w++)
        {
            double[] gaps = [.. Enumerable.Range(0, repeats).Select(r => (double)results[r, 0].Completed - results[r, w].Completed)];
            var mean = gaps.Average();
            var error = Math.Sqrt(gaps.Sum(g => (g - mean) * (g - mean)) / Math.Max(1, repeats - 1) / repeats);
            Console.WriteLine($"uk order minus {ways[w].Name}: {mean:+0.0;-0.0} transplants done (95% interval {mean - 1.96 * error:+0.0;-0.0} to {mean + 1.96 * error:+0.0;-0.0})");
        }

        return 0;
    }

    private static int Bench()
    {
        Console.WriteLine($"{"pairs",7}{"altruists",11}{"exchanges",11}{"solve ms",10}{"worst ms",10}{"relaxed",9}{"check ms",10}");
        HierarchicalMatcher.Solve(Pool(1, 100, 4), Policy.Uk); // warm up
        foreach (var (pairs, altruists) in new[] { (100, 4), (200, 8), (250, 10), (300, 12) })
        {
            var (options, nodes) = (0, 0);
            var (solve, check) = (new List<double>(), new List<double>());
            const int seeds = 10;
            for (var seed = 1; seed <= seeds; seed++)
            {
                var graph = Pool(seed, pairs, altruists);
                var plan = HierarchicalMatcher.Solve(graph, Policy.Uk);
                var clock = Stopwatch.StartNew();
                if (!CertificateChecker.Check(graph, plan.Certificate!).Holds)
                {
                    Console.WriteLine($"Proof rejected for seed {seed}.");
                    return 1;
                }

                check.Add(clock.Elapsed.TotalMilliseconds);
                solve.Add(plan.Statistics.Elapsed.TotalMilliseconds);
                options += plan.Statistics.Options;
                nodes += plan.Statistics.Nodes;
            }

            Console.WriteLine($"{pairs,7}{altruists,11}{options / seeds,11:N0}{solve.Average(),10:N0}{solve.Max(),10:N0}{nodes / (double)seeds,9:N1}{check.Average(),10:N0}");
        }

        return 0;
    }
}
