using System.Collections.Immutable;
using System.Diagnostics;
using Kidney.Domain;

namespace Kidney.Optimiser;

/// <param name="Options">How many exchanges were possible.</param>
/// <param name="Nodes">Relaxed problems solved, over all goals. One per goal means no branching was needed.</param>
public sealed record MatchStatistics(int Options, int Nodes, int Pivots, TimeSpan Elapsed);

public sealed record MatchPlan(ImmutableArray<Exchange> Exchanges, Certificate? Certificate, MatchStatistics Statistics)
{
    public int Transplants => Exchanges.Sum(e => e.Size);
}

/// <summary>Takes the goals in order, and fixes each result before moving to the next.</summary>
public static class HierarchicalMatcher
{
    public const int DefaultNodeLimit = 20_000;

    public static MatchPlan Solve(
        CompatibilityGraph graph, Policy policy, int nodeLimit = DefaultNodeLimit, CancellationToken cancel = default)
    {
        ArgumentNullException.ThrowIfNull(graph);
        ArgumentNullException.ThrowIfNull(policy);
        var clock = Stopwatch.StartNew();
        var exchanges = ExchangeFinder.FindAll(graph);
        var floors = ImmutableArray<Floor>.Empty;
        var proofs = ImmutableArray.CreateBuilder<GoalProof>();
        int[] chosen = [];
        var (nodes, pivots) = (0, 0);
        foreach (var goal in policy.Goals)
        {
            long[] values = [.. exchanges.Select(e => Policy.ValueOf(goal, e))];
            var found = BranchAndBound.Solve(new PackingProblem(graph.Count, exchanges, values, floors), chosen, StepFor(goal, proofs), nodeLimit, cancel);
            chosen = found.Chosen;
            nodes += found.Nodes;
            pivots += found.Pivots;
            proofs.Add(new GoalProof(goal, found.Value, found.Proof));
            floors = floors.Add(new Floor(values, found.Value));
        }

        ImmutableArray<Exchange> plan = [.. chosen.Order().Select(c => exchanges[c])];
        var certificate = new Certificate(
            graph.Fingerprint(), policy.Name, [.. plan.Select(e => e.Members)], proofs.ToImmutable());
        return new MatchPlan(plan, certificate, new MatchStatistics(exchanges.Length, nodes, pivots, clock.Elapsed));
    }

    /// <summary>
    /// Once the number of transplants is settled, two-ways and three-ways must add up to it: T = 2a + 3b. So b is
    /// odd when T is odd and even when T is even, and the number of three-ways can only fall two at a time.
    /// Without this the search spends hundreds of branches ruling out "one fewer".
    /// </summary>
    private static int StepFor(Goal goal, IEnumerable<GoalProof> settled) =>
        goal == Goal.FewerThreeWays && settled.Any(p => p.Goal == Goal.Transplants) ? 2 : 1;
}

/// <summary>
/// The approach a spreadsheet would take: pick the exchange with the best score per transplant, cross
/// those people off, repeat. Kept as the baseline.
/// </summary>
public static class GreedyMatcher
{
    public static MatchPlan Solve(CompatibilityGraph graph)
    {
        ArgumentNullException.ThrowIfNull(graph);
        var clock = Stopwatch.StartNew();
        var exchanges = ExchangeFinder.FindAll(graph);
        var used = new bool[graph.Count];
        var plan = ImmutableArray.CreateBuilder<Exchange>();
        foreach (var exchange in exchanges.OrderByDescending(e => (double)e.Weight / e.Size).ThenBy(e => e.Size))
        {
            if (exchange.Members.Any(m => used[m]))
            {
                continue;
            }

            plan.Add(exchange);
            foreach (var member in exchange.Members)
            {
                used[member] = true;
            }
        }

        return new MatchPlan(plan.ToImmutable(), null, new MatchStatistics(exchanges.Length, 0, 0, clock.Elapsed));
    }
}
