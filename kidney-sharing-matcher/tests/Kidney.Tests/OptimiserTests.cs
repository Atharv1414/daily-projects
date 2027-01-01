using System.Collections.Immutable;
using Kidney.Domain;
using Kidney.Optimiser;
using Kidney.Verification;

namespace Kidney.Tests;

public class OptimiserTests
{
    public static TheoryData<int, int, double> Tangles()
    {
        var data = new TheoryData<int, int, double>();
        for (var seed = 1; seed <= 120; seed++)
        {
            data.Add(seed, 6 + seed % 5, 0.2 + seed % 4 * 0.1);
        }

        return data;
    }

    [Theory]
    [MemberData(nameof(Tangles))]
    public void It_agrees_with_trying_every_possible_plan(int seed, int pairs, double density)
    {
        var graph = Given.Tangle(seed, pairs, density);
        foreach (var policy in new[] { Policy.Uk, Policy.MostTransplants })
        {
            var plan = HierarchicalMatcher.Solve(graph, policy);
            long[] reached = [.. policy.Goals.Select(g => plan.Exchanges.Sum(e => Policy.ValueOf(g, e)))];
            Assert.Equal(BestByTryingEverything(graph, policy), reached);
            Assert.Equal(plan.Exchanges.Sum(e => e.Size), plan.Exchanges.SelectMany(e => e.Members).Distinct().Count());
        }
    }

    [Theory]
    [InlineData(1, 60, 3)]
    [InlineData(2, 120, 5)]
    [InlineData(3, 160, 0)]
    [InlineData(4, 200, 8)]
    public void Every_plan_comes_with_a_proof_that_the_separate_checker_accepts(int seed, int pairs, int altruists)
    {
        var graph = Given.RandomPool(seed, pairs, altruists);
        foreach (var policy in new[] { Policy.Uk, Policy.MostTransplants })
        {
            var verdict = CertificateChecker.Check(graph, HierarchicalMatcher.Solve(graph, policy).Certificate!);
            Assert.True(verdict.Holds, verdict.Problem);
        }
    }

    [Fact]
    public void Proofs_that_need_branches_are_accepted_as_well()
    {
        var branched = 0;
        for (var seed = 1; seed <= 10; seed++)
        {
            var graph = Given.RandomPool(seed, 200, 8);
            var certificate = HierarchicalMatcher.Solve(graph, Policy.Uk).Certificate!;
            branched += certificate.Goals.Any(g => g.Proof is SplitNode) ? 1 : 0;
            Assert.True(CertificateChecker.Check(graph, certificate).Holds);
        }

        Assert.True(branched > 0, "None of these pools needed a branch, so the test proves nothing.");
    }

    [Fact]
    public void An_earlier_goal_is_never_given_up_for_a_later_one()
    {
        // One ring of three with nothing inside it, against one direct swap between 0 and 3.
        var graph = Given.Gifts(4, (0, 1), (1, 2), (2, 0), (0, 3), (3, 0));
        Assert.Equal([0, 3], Assert.Single(HierarchicalMatcher.Solve(graph, Policy.Uk).Exchanges).Members.AsEnumerable());
        Assert.Equal([0, 1, 2], Assert.Single(HierarchicalMatcher.Solve(graph, Policy.MostTransplants).Exchanges).Members.AsEnumerable());
    }

    [Fact]
    public void Overlapping_swaps_do_not_fool_the_relaxation()
    {
        // Three people who can all swap in twos: on paper half of each swap would count as one and a half.
        var graph = Given.Gifts(5, (0, 1), (1, 0), (1, 2), (2, 1), (2, 3), (3, 2), (3, 4), (4, 3), (4, 0), (0, 4));
        var plan = HierarchicalMatcher.Solve(graph, Policy.Uk);
        Assert.Equal(2, plan.Exchanges.Length);
        Assert.True(CertificateChecker.Check(graph, plan.Certificate!).Holds);
    }

    [Fact]
    public void Three_three_ways_are_swapped_for_three_pairs_and_one_when_that_helps_as_many()
    {
        // Nine people: {0,1,2} {3,4,5} {6,7,8} as rings with back-ups, or swaps 1-2, 4-5, 7-8 and the ring 0,3,6.
        (int, int)[] gifts = [(0, 1), (1, 2), (2, 0), (2, 1), (3, 4), (4, 5), (5, 3), (5, 4), (6, 7), (7, 8), (8, 6), (8, 7), (0, 3), (3, 6), (6, 0)];
        var plan = HierarchicalMatcher.Solve(Given.Gifts(9, gifts), Policy.Uk);
        Assert.Equal(9, plan.Transplants);
        Assert.Equal(1, plan.Exchanges.Count(e => e.Size == 3));
    }

    [Fact]
    public void An_empty_pool_gives_an_empty_proved_plan()
    {
        var graph = CompatibilityGraph.Build([]);
        var plan = HierarchicalMatcher.Solve(graph, Policy.Uk);
        Assert.Empty(plan.Exchanges);
        Assert.True(CertificateChecker.Check(graph, plan.Certificate!).Holds);
    }

    [Fact]
    public void The_same_pool_always_gives_the_same_plan()
    {
        var first = HierarchicalMatcher.Solve(Given.RandomPool(9, 120, 5), Policy.Uk);
        var second = HierarchicalMatcher.Solve(Given.RandomPool(9, 120, 5), Policy.Uk);
        Assert.Equal(first.Exchanges.Select(e => string.Join('>', e.Members)), second.Exchanges.Select(e => string.Join('>', e.Members)));
    }

    [Fact]
    public void It_says_so_when_it_runs_out_of_branches_instead_of_guessing() =>
        Assert.Throws<SolverException>(() => HierarchicalMatcher.Solve(Given.RandomPool(4, 60, 2), Policy.Uk, nodeLimit: 0));

    [Fact]
    public void It_can_be_cancelled()
    {
        using var source = new CancellationTokenSource();
        source.Cancel();
        Assert.Throws<OperationCanceledException>(() => HierarchicalMatcher.Solve(Given.RandomPool(4, 60, 2), Policy.Uk, cancel: source.Token));
    }

    [Fact]
    public void The_greedy_baseline_is_valid_and_never_beats_the_proved_maximum()
    {
        for (var seed = 1; seed <= 10; seed++)
        {
            var graph = Given.RandomPool(seed, 80, 3);
            var greedy = GreedyMatcher.Solve(graph);
            Assert.Equal(greedy.Transplants, greedy.Exchanges.SelectMany(e => e.Members).Distinct().Count());
            Assert.True(greedy.Transplants <= HierarchicalMatcher.Solve(graph, Policy.MostTransplants).Transplants);
        }
    }

    /// <summary>Walks through every set of exchanges that do not overlap.</summary>
    private static long[] BestByTryingEverything(CompatibilityGraph graph, Policy policy)
    {
        var all = ExchangeFinder.FindAll(graph);
        var best = new long[policy.Goals.Length];
        var used = new bool[graph.Count];
        void Walk(int from, ImmutableArray<long> reached)
        {
            if (Compare(reached, best) > 0)
            {
                best = [.. reached];
            }

            for (var c = from; c < all.Length; c++)
            {
                if (all[c].Members.Any(m => used[m]))
                {
                    continue;
                }

                Mark(all[c], true);
                Walk(c + 1, [.. reached.Select((v, g) => v + Policy.ValueOf(policy.Goals[g], all[c]))]);
                Mark(all[c], false);
            }
        }

        void Mark(Exchange exchange, bool value)
        {
            foreach (var m in exchange.Members)
            {
                used[m] = value;
            }
        }

        Walk(0, [.. best]);
        return best;
    }

    private static int Compare(ImmutableArray<long> a, long[] b)
    {
        for (var i = 0; i < b.Length; i++)
        {
            if (a[i] != b[i])
            {
                return a[i].CompareTo(b[i]);
            }
        }

        return 0;
    }
}
