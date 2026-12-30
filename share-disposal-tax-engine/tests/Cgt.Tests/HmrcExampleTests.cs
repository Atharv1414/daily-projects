using Cgt.Domain;
using static Cgt.Tests.Given;

namespace Cgt.Tests;

/// <summary>
/// HMRC's own worked examples: Capital Gains Manual CG51560 and CG51590, helpsheet HS284 (2024) and the GOV.UK rates page.
/// HMRC rounds to whole pounds, sometimes up and sometimes down, so pool costs are compared to within a pound.
/// </summary>
public sealed class HmrcExampleTests
{
    [Fact]
    public void CG51590_Example1_MsDavy()
    {
        var result = Match(
        [
            Buy("2006-04-15", 1000, 1300), Buy("2006-08-04", 1000, 1450), Buy("2007-01-19", 500, 950),
            Sell("2010-03-16", 2000, 6850), Buy("2010-04-07", 2000, 6790), Sell("2010-12-10", 2200, 7700),
        ]);

        Assert.Equal([60m, 4444m], result.Disposals.Select(d => d.Gain));
        Assert.Equal(MatchRule.ThirtyDay, Assert.Single(result.Disposals[0].Parts).Rule);
        Assert.Equal(new Holding(X, Quantity.From(300), 444m), result.Holding);
    }

    [Fact]
    public void CG51590_Example2_MrBrowne_RightsIssueJoinsThePool()
    {
        var result = Match(
        [
            Buy("2008-08-17", 10_000, 2500), Buy("2009-04-01", 10_000, 2600), Rights("2009-10-08", 4000, 1060), Sell("2012-12-10", 7500, 3000),
        ]);

        // The manual prints a pool of £4,236 left. £6,160 less £1,925 is £4,235, so that line is a slip in the manual.
        Assert.Equal(1075m, Assert.Single(result.Disposals).Gain);
        Assert.Equal(new Holding(X, Quantity.From(16_500), 4235m), result.Holding);
    }

    [Theory]
    [InlineData("Mrs Mountain", 21_500, 83_500, 16_500, 114_675, 50_594, 19_419)]
    [InlineData("Peninsula Trust", 45_000, 33_600, 20_000, 39_000, 24_066, 18_666)]
    public void CG51590_Examples3And4_PoolAfterSeveralPurchases(string who, int held, int cost, int sold, int proceeds, int gain, int left)
    {
        var result = Match([Buy("2005-03-31", held, cost), Sell("2013-06-13", sold, proceeds)]);

        Assert.True(Math.Abs(gain - result.Disposals[0].Gain) < 1m, who);
        Assert.True(Math.Abs(left - result.Holding.Cost) < 1m, who);
    }

    [Theory]
    [InlineData("2011-07-01", 1000, 1000, "2011-07-31", 1000, 1000)] // Miss A: day 30 is inside the window
    [InlineData("2012-03-27", 2500, 1700, "2012-03-30", 500, 500)] // Mr B: only the 500 bought back are paired
    [InlineData("2009-02-28", 10_000, 2000, "2009-03-31", 3000, 0)] // Mrs C: day 31 is outside
    public void CG51560_TheThirtyDayWindow(string sold, int held, int quantity, string bought, int boughtBack, int paired)
    {
        var result = Match([Buy("2008-05-01", held, 1000), Sell(sold, quantity, 5000), Buy(bought, boughtBack, 900)]);

        var matched = result.Disposals.Single().Parts.Where(p => p.Rule == MatchRule.ThirtyDay).Aggregate(Quantity.Zero, (sum, p) => sum + p.Quantity);
        Assert.Equal(Quantity.From(paired), matched);
    }

    [Fact]
    public void HS284_Example2_MrSchneider()
    {
        var result = Match([Buy("2015-01-05", 9500, 9500), Sell("2023-08-30", 4000, 6000), Buy("2023-09-11", 500, 850)]);

        var paired = result.Disposals.Single().Parts[0];
        Assert.Equal((MatchRule.ThirtyDay, 750m, 850m, -100m), (paired.Rule, paired.Proceeds, paired.Cost, paired.Gain));
        Assert.Equal(Quantity.From(3500), result.Disposals.Single().Parts[1].Quantity);
    }

    [Theory]
    [InlineData(12_600, 1_728)]
    [InlineData(52_600, 10_842)]
    public void GovUk_TaxOnGainsIn2026_27(int gains, int tax)
    {
        var disposals = Match([Buy("2020-01-06", 100, 1000), Sell("2026-05-01", 100, 1000 + gains)]).Disposals;

        var year = Assert.Single(YearCalculator.Calculate(disposals, new Dictionary<TaxYear, decimal> { [new(2026)] = 20_000m }));

        Assert.Equal(new TaxRange(tax, tax), year.Tax);
    }
}
