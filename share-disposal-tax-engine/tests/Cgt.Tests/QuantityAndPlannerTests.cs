using System.Numerics;
using Cgt.Domain;
using static Cgt.Tests.Given;

namespace Cgt.Tests;

public sealed class QuantityAndPlannerTests
{
    [Fact]
    public void Quantity_IsExactWhereDecimalsAreNot()
    {
        var third = Quantity.From(100) / Quantity.From(3);

        Assert.Equal(Quantity.From(100), third + third + third);
        Assert.Equal(Quantity.From(0.1m) + Quantity.From(0.2m), Quantity.From(0.3m));
        Assert.True(default(Quantity) == Quantity.Zero && Quantity.Zero < third);
        Assert.Equal(Quantity.From(1.50m).GetHashCode(), Quantity.From(1.5m).GetHashCode());
        Assert.Throws<DivideByZeroException>(() => third / Quantity.Zero);
    }

    [Theory]
    [InlineData(1.00, 1, 3, 0.33)]
    [InlineData(1.00, 2, 3, 0.67)]
    [InlineData(0.01, 1, 2, 0.00)] // half a penny goes to the even side
    [InlineData(0.03, 1, 2, 0.02)]
    [InlineData(-1.00, 2, 3, -0.67)]
    public void Apportion_RoundsToThePenny(double money, int part, int whole, double expected) =>
        Assert.Equal((decimal)expected, Quantity.Apportion((decimal)money, Quantity.From(part), Quantity.From(whole)));

    [Fact]
    public void WhatIf_ShowsThatBuyingBackChangesASaleAlreadyMade()
    {
        var ledger = new Ledger([Buy("2021-05-04", 1000, 1000), Sell("2025-04-01", 1000, 11_000)], []);
        var incomes = new Dictionary<TaxYear, decimal> { [new(2024)] = 60_000m };

        var result = SalePlanner.Try(ledger, incomes, Buy("2025-04-20", 1000, 10_500));

        Assert.Equal((10_000m, 500m), (result.GainBefore, result.GainAfter));
        Assert.Equal((1_680m, 0m), (result.TaxBefore.Highest, result.TaxAfter.Highest));
        Assert.Equal(Day("2025-04-01"), Assert.Single(result.ChangedDisposals).Date);
    }

    [Fact]
    public void MostShares_IsTheLastOneThatFits()
    {
        var ledger = new Ledger([Buy("2021-05-04", 1000, 1000)], []);

        // Each share gains £2, so 1,500 of gain is 750 shares; and one more does not fit.
        Assert.Equal(new BigInteger(750), SalePlanner.MostSharesWithin(ledger, X, Day("2025-06-02"), 3m, 1500m));
        Assert.Equal(new BigInteger(1000), SalePlanner.MostSharesWithin(ledger, X, Day("2025-06-02"), 0.5m, 0m));
        Assert.Equal(BigInteger.Zero, SalePlanner.MostSharesWithin(ledger, X, Day("2025-06-02"), 3m, 0m));
    }

    [Fact]
    public void MostShares_AgreesWithTryingEveryNumber()
    {
        for (var seed = 0; seed < 60; seed++)
        {
            var random = new Random(seed);
            var date = Day("2025-06-02");
            var ledger = new Ledger([Buy("2021-05-04", random.Next(5, 40), random.Next(10, 200)), Buy("2025-06-02", random.Next(1, 20), random.Next(10, 200))], []);
            var (price, limit) = (random.Next(1, 12), random.Next(0, 60));
            var held = (int)ledger.Trades.Sum(t => t.Quantity.ToDecimal());

            var best = Enumerable.Range(1, held)
                .Where(n => Match([.. ledger.Trades, Sell("2025-06-02", n, n * price)]).Disposals.Single().Gain <= limit)
                .DefaultIfEmpty(0).Max();

            Assert.Equal(new BigInteger(best), SalePlanner.MostSharesWithin(ledger, X, date, price, limit));
        }
    }
}
