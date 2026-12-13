using AdDecisioning.Domain;

namespace AdDecisioning.Tests;

public class OptimiserTests
{
    private static readonly AdCategory[] Categories = [AdCategory.Retail, AdCategory.Finance, AdCategory.Travel, AdCategory.Food, AdCategory.Telecoms];
    private static readonly int[] Lengths = [10, 15, 20, 30, 40, 60];

    private static long Value(IEnumerable<(Candidate C, Creative Cr)> picks) => picks.Sum(p => PodValue.Of(p.C, p.Cr));

    /// <summary>Exhaustive search over every subset and creative choice: the oracle for small instances.</summary>
    private static long BruteForce(List<Candidate> candidates, int maxSeconds, int maxSlots)
    {
        long best = 0;
        void Go(int i, int seconds, int slots, long value, HashSet<AdCategory> cats, HashSet<string> advs)
        {
            best = Math.Max(best, value);
            if (i == candidates.Count)
            {
                return;
            }

            Go(i + 1, seconds, slots, value, cats, advs);
            var c = candidates[i];
            if (slots == maxSlots || cats.Contains(c.Line.Category) || advs.Contains(c.Line.Advertiser))
            {
                return;
            }

            cats.Add(c.Line.Category);
            advs.Add(c.Line.Advertiser);
            foreach (var cr in c.Creatives.Where(cr => seconds + cr.DurationSeconds <= maxSeconds))
            {
                Go(i + 1, seconds + cr.DurationSeconds, slots + 1, value + PodValue.Of(c, cr), cats, advs);
            }

            cats.Remove(c.Line.Category);
            advs.Remove(c.Line.Advertiser);
        }

        Go(0, 0, 0, 0, [], []);
        return best;
    }

    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(3)]
    [InlineData(4)]
    [InlineData(5)]
    public void Knapsack_MatchesExhaustiveSearch_OnRandomBreaks(int seed)
    {
        var rng = new Random(seed);
        for (var trial = 0; trial < 60; trial++)
        {
            var n = rng.Next(1, 9);
            var candidates = Enumerable.Range(0, n).Select(i =>
            {
                var lengths = Lengths.Where(_ => rng.NextDouble() < 0.4).DefaultIfEmpty(30).ToArray();
                var tier = (Tier)rng.Next(2, 4);
                return Build.Cand($"l{i}", tier, Categories[rng.Next(Categories.Length)], rng.Next(500, 3000), $"adv{rng.Next(4)}", lengths);
            }).ToList();
            var maxSeconds = 30 + (5 * rng.Next(0, 19));
            var maxSlots = rng.Next(1, 6);

            var picks = new KnapsackPodAssembler().Assemble(candidates, maxSeconds, maxSlots);

            Assert.Equal(BruteForce(candidates, maxSeconds, maxSlots), Value(picks));
            Assert.True(picks.Sum(p => p.Creative.DurationSeconds) <= maxSeconds);
            Assert.True(picks.Count <= maxSlots);
            Assert.Equal(picks.Count, picks.Select(p => p.Candidate.Line.Category).Distinct().Count());
            Assert.Equal(picks.Count, picks.Select(p => p.Candidate.Line.Advertiser).Distinct().Count());
        }
    }

    [Fact]
    public void Knapsack_NeverDoesWorseThanGreedy()
    {
        var rng = new Random(42);
        var strictlyBetter = 0;
        for (var trial = 0; trial < 500; trial++)
        {
            var candidates = Enumerable.Range(0, rng.Next(2, 10))
                .Select(i => Build.Cand($"l{i}", Tier.Standard, Categories[rng.Next(Categories.Length)], rng.Next(800, 2500), $"a{i}", Lengths.Where(_ => rng.NextDouble() < 0.5).DefaultIfEmpty(20).ToArray()))
                .ToList();
            var greedy = Value(new GreedyPodAssembler().Assemble(candidates, 90, 5));
            var optimal = Value(new KnapsackPodAssembler().Assemble(candidates, 90, 5));
            Assert.True(optimal >= greedy);
            strictlyBetter += optimal > greedy ? 1 : 0;
        }

        Assert.True(strictlyBetter > 50, $"expected the optimiser to beat greedy often, got {strictlyBetter}/500");
    }

    [Fact]
    public void Greedy_StrandsSecondsThatKnapsackUses()
    {
        // 60s break: greedy takes the best line's 40" spot and then nothing else fits; knapsack takes two 30" spots.
        var candidates = new[]
        {
            Build.Cand("big", Tier.Standard, AdCategory.Retail, 2000, null, 40, 30),
            Build.Cand("other", Tier.Standard, AdCategory.Finance, 1900, null, 30),
        };
        var greedy = new GreedyPodAssembler().Assemble(candidates, 60, 5);
        var optimal = new KnapsackPodAssembler().Assemble(candidates, 60, 5);
        Assert.Single(greedy);
        Assert.Equal(2, optimal.Count);
        Assert.Equal(60, optimal.Sum(p => p.Creative.DurationSeconds));
    }

    [Fact]
    public void SponsorshipOutranksAnyNumberOfStandardSpots()
    {
        var candidates = new List<Candidate> { Build.Cand("spon", Tier.Sponsorship, AdCategory.Finance, 100, null, 60) };
        candidates.AddRange(Enumerable.Range(0, 4).Select(i => Build.Cand($"s{i}", Tier.Standard, Categories[i + 1], 9000, null, 15)));
        var picks = new KnapsackPodAssembler().Assemble(candidates, 60, 5);
        Assert.Equal("spon", Assert.Single(picks).Candidate.Line.Id);
    }

    [Fact]
    public void SameAdvertiserAcrossCategories_IsResolvedByBranching()
    {
        var candidates = new[]
        {
            Build.Cand("car", Tier.Standard, AdCategory.Automotive, 2000, "Brannock"),
            Build.Cand("loan", Tier.Standard, AdCategory.Finance, 1800, "Brannock"),
            Build.Cand("trip", Tier.Standard, AdCategory.Travel, 1000, "Saltmarsh"),
        };
        var picks = new KnapsackPodAssembler().Assemble(candidates, 60, 5);
        Assert.Equal(["car", "trip"], picks.Select(p => p.Candidate.Line.Id).Order().ToArray());
    }

    [Fact]
    public void ShadowPrice_CanMakeAShortSpotNotWorthPlacing()
    {
        var plain = Build.Cand("l", Tier.Standard, AdCategory.Retail, 2000, null, 10);
        var priced = plain with { ShadowPrice = 1500 };
        Assert.Single(new KnapsackPodAssembler().Assemble([plain], 30, 3));
        Assert.Empty(new KnapsackPodAssembler().Assemble([priced], 30, 3));
    }

    [Theory]
    [InlineData(10, 50)]
    [InlineData(30, 100)]
    [InlineData(60, 200)]
    public void LengthFactor_PricesPerThirtySecondEquivalent(int seconds, int percent)
    {
        Assert.Equal(percent, LengthFactor.PercentFor(seconds));
        Assert.Equal(2000L * percent / 100, LengthFactor.Price(2000, seconds));
    }
}
