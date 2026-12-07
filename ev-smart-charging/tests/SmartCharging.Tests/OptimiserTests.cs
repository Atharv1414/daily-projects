using SmartCharging.Domain;

namespace SmartCharging.Tests;

public class MinCostFlowTests
{
    [Fact]
    public void Solve_SmallNetwork_FindsKnownOptimum()
    {
        // Two routes of capacity 4: a cheap one (cost 1+1) limited to 3 units, and a dear one (cost 5).
        var g = new MinCostFlow(4);
        var cheap1 = g.AddEdge(0, 1, 3, 1);
        g.AddEdge(1, 3, 4, 1);
        var dear = g.AddEdge(0, 2, 4, 5);
        g.AddEdge(2, 3, 4, 0);

        var (flow, cost) = g.Solve(0, 3);

        Assert.Equal(7, flow);
        Assert.Equal((3 * 2) + (4 * 5), cost);
        Assert.Equal(3, g.Flow(cheap1));
        Assert.Equal(4, g.Flow(dear));
    }

    [Fact]
    public void Solve_NegativeEdgeCosts_AreHandledByInitialPotentials()
    {
        var g = new MinCostFlow(4);
        g.AddEdge(0, 1, 5, -10);
        g.AddEdge(0, 2, 5, -2);
        g.AddEdge(1, 3, 2, 3);
        g.AddEdge(2, 3, 5, 0);

        var (flow, cost) = g.Solve(0, 3);

        Assert.Equal(7, flow);
        Assert.Equal((2 * -7) + (5 * -2), cost);
    }

    [Fact]
    public void Solve_UsesReverseEdgesToUndoAGreedyFirstPath()
    {
        // The classic case where the first shortest path must be partly cancelled to reach max flow.
        var g = new MinCostFlow(4);
        g.AddEdge(0, 1, 1, 1);
        g.AddEdge(0, 2, 1, 2);
        g.AddEdge(1, 2, 1, 0);
        g.AddEdge(1, 3, 1, 3);
        g.AddEdge(2, 3, 1, 1);

        var (flow, cost) = g.Solve(0, 3);

        Assert.Equal(2, flow);
        Assert.Equal(7, cost);
    }

    [Fact]
    public void Solve_NegativeCycle_IsRejected()
    {
        var g = new MinCostFlow(3);
        g.AddEdge(0, 1, 1, 0);
        g.AddEdge(1, 2, 1, -5);
        g.AddEdge(2, 1, 1, -5);

        Assert.Throws<InvalidOperationException>(() => g.Solve(0, 2));
    }
}

public class WaterFillTests
{
    [Theory]
    [InlineData(new long[] { 10, 10, 10 }, 30, new long[] { 10, 10, 10 })]
    [InlineData(new long[] { 10, 10, 10 }, 15, new long[] { 5, 5, 5 })]
    [InlineData(new long[] { 2, 10, 10 }, 15, new long[] { 2, 6, 7 })]
    [InlineData(new long[] { 2, 3 }, 100, new long[] { 2, 3 })]
    [InlineData(new long[] { 5 }, 0, new long[] { 0 })]
    public void Allocate_SplitsMaxMinFairly(long[] caps, long budget, long[] expected) =>
        Assert.Equal(expected, WaterFill.Allocate(caps, budget));

    [Fact]
    public void Allocate_RandomInputs_RespectCapsBudgetAndFairness()
    {
        var rng = new Random(42);
        for (var trial = 0; trial < 500; trial++)
        {
            var caps = Enumerable.Range(0, rng.Next(1, 12)).Select(_ => (long)rng.Next(0, 5000)).ToArray();
            var budget = (long)rng.Next(0, 30000);
            var got = WaterFill.Allocate(caps, budget);

            Assert.All(got.Zip(caps), x => Assert.InRange(x.First, 0, x.Second));
            Assert.Equal(Math.Min(budget, caps.Sum()), got.Sum());

            // Max-min fair: anyone short of their cap gets at least (almost) as much as everyone else.
            var unsatisfied = got.Zip(caps).Where(x => x.First < x.Second).Select(x => x.First).ToList();
            if (unsatisfied.Count > 0)
            {
                Assert.True(got.Max() - unsatisfied.Min() <= 1, $"trial {trial}: not fair");
            }
        }
    }
}
