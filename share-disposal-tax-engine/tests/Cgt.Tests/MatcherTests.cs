using Cgt.Domain;
using static Cgt.Tests.Given;

namespace Cgt.Tests;

public sealed class MatcherTests
{
    [Fact]
    public void SameDayPurchase_ComesBeforeAnythingElse_EvenAnEarlierClaim()
    {
        // The first sale would like the purchase on the 10th, but that day's own sale has first call on it.
        var result = Match(
        [
            Buy("2024-01-02", 200, 200), Sell("2024-05-01", 100, 300), Sell("2024-05-10", 60, 200), Buy("2024-05-10", 100, 250),
        ]);

        Assert.Equal([(MatchRule.ThirtyDay, 40), (MatchRule.Pool, 60)], result.Disposals[0].Parts.Select(p => (p.Rule, (int)p.Quantity.ToDecimal())));
        Assert.Equal([(MatchRule.SameDay, 60)], result.Disposals[1].Parts.Select(p => (p.Rule, (int)p.Quantity.ToDecimal())));
    }

    [Fact]
    public void EarlierSaleTakesTheEarliestPurchase()
    {
        var result = Match(
        [
            Buy("2024-01-02", 100, 100), Sell("2024-05-01", 50, 300), Sell("2024-05-03", 50, 300),
            Buy("2024-05-20", 60, 60), Buy("2024-05-25", 40, 80),
        ]);

        Assert.Equal([Day("2024-05-20")], result.Disposals[0].Parts.Select(p => p.AcquiredOn));
        Assert.Equal([Day("2024-05-20"), Day("2024-05-25")], result.Disposals[1].Parts.Select(p => p.AcquiredOn));
        Assert.Equal(100m, result.Holding.Cost);
    }

    [Fact]
    public void SalesOnOneDay_AreOneSale()
    {
        var result = Match([Buy("2024-01-02", 100, 100), Sell("2024-05-01", 30, 90), Sell("2024-05-01", 20, 70)]);

        var disposal = Assert.Single(result.Disposals);
        Assert.Equal((Quantity.From(50), 160m, 110m), (disposal.Quantity, disposal.Proceeds, disposal.Gain));
    }

    [Fact]
    public void SplitBetweenSaleAndRebuy_IsSeenThrough()
    {
        // 100 old shares sold, 2-for-1 split, 200 new shares bought: the whole sale is matched.
        var result = Match(
            [Buy("2024-01-02", 100, 100), Sell("2024-05-01", 100, 500), Buy("2024-05-20", 200, 480)],
            new ShareSplit(X, Day("2024-05-10"), 2, 1));

        var part = Assert.Single(Assert.Single(result.Disposals).Parts);
        Assert.Equal((MatchRule.ThirtyDay, Quantity.From(100), 20m), (part.Rule, part.Quantity, part.Gain));
        Assert.Equal(new Holding(X, Quantity.From(200), 100m), result.Holding);
    }

    [Fact]
    public void ConsolidationThatLeavesThirds_StillSellsDownToExactlyNothing()
    {
        var split = new ShareSplit(X, Day("2024-02-01"), 1, 3);
        var third = Match([Buy("2024-01-02", 100, 100)], split).Holding.Quantity;
        Assert.Equal(Quantity.From(100) / Quantity.From(3), third);

        var trades = new[] { Buy("2024-01-02", 100, 100), Sell("2024-03-01", 33, 200) };
        Assert.Equal(Quantity.Ratio(1, 3), Match(trades, split).Holding.Quantity);
        Assert.Equal(1m, Match(trades, split).Holding.Cost);
    }

    [Fact]
    public void FundIncome_IsAddedToCost_ForSharesHeldThatMorning()
    {
        var income = new NotionalDistribution(X, Day("2024-03-01"), 0.25m);
        var result = Match([Buy("2024-01-02", 100, 100), Buy("2024-03-01", 50, 60), Sell("2024-06-01", 150, 300)], income);

        Assert.Equal(25m, result.CostAdjustments);
        Assert.Equal(300m - 185m, result.Disposals.Single().Gain);
    }

    [Fact]
    public void FundIncome_WhileOutOfTheFund_IsNotCounted()
    {
        // The pool still holds 100 "in law" because the sale is matched forward, but nobody was paid on them.
        var result = Match(
            [Buy("2024-01-02", 100, 100), Sell("2024-02-20", 100, 150), Buy("2024-03-05", 100, 140)],
            new NotionalDistribution(X, Day("2024-03-01"), 0.25m));

        Assert.Equal(0m, result.CostAdjustments);
        Assert.Equal(new Holding(X, Quantity.From(100), 100m), result.Holding);
    }

    [Fact]
    public void ReturnOfCapital_ReducesCost_AndIsRefusedWhenItIsMoreThanTheCost()
    {
        Assert.Equal(90m, Match([Buy("2024-01-02", 100, 100)], new CapitalReturn(X, Day("2024-03-01"), 0.1m)).Holding.Cost);
        Assert.Throws<CgtException>(() => Match([Buy("2024-01-02", 100, 100)], new CapitalReturn(X, Day("2024-03-01"), 1.1m)));
    }

    [Theory]
    [InlineData("2024-05-20")] // even a purchase inside the window does not excuse selling what was not there
    [InlineData("2024-08-20")]
    public void SellingMoreThanWasHeld_NamesTheDayAndTheGap(string later)
    {
        var gap = Assert.Throws<ShortPositionException>(() => Match([Buy("2024-01-02", 100, 100), Sell("2024-05-01", 130, 500), Buy(later, 30, 90)]));

        Assert.Equal((Day("2024-05-01"), Quantity.From(30)), (gap.Date, gap.Missing));
        Assert.Contains("30 are missing", gap.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void RightsShares_AreNeverMatchedWithASale()
    {
        var result = Match([Buy("2024-01-02", 100, 100), Sell("2024-05-01", 50, 90), Rights("2024-05-10", 10, 5)]);

        Assert.Equal(MatchRule.Pool, Assert.Single(result.Disposals.Single().Parts).Rule);
        Assert.Equal(55m, result.Holding.Cost);
    }

    [Fact]
    public void AFigureIsProvisional_ForThirtyDays()
    {
        var disposal = Match([Buy("2024-01-02", 100, 100), Sell("2024-05-01", 50, 90)]).Disposals.Single();

        Assert.True(disposal.IsProvisionalOn(Day("2024-05-31")));
        Assert.False(disposal.IsProvisionalOn(Day("2024-06-01")));
    }

    [Fact]
    public void BrokersArePooledTogether_ButIsasAreInvisible()
    {
        var ledger = new Ledger(
        [
            Buy("2024-01-02", 100, 100, account: "a"),
            Buy("2024-01-03", 100, 300, account: "b"),
            Sell("2024-05-01", 100, 500, account: "a"),
            Buy("2024-05-02", 100, 490, wrapper: Wrapper.Isa),
        ],
        []);

        var disposal = Assert.Single(Statement.For(ledger, new Dictionary<TaxYear, decimal>()).Disposals);

        Assert.Equal((MatchRule.Pool, 200m), (disposal.Parts.Single().Rule, disposal.Cost));
    }
}
