using Cgt.Domain;
using static Cgt.Tests.Given;

namespace Cgt.Tests;

public sealed class YearTests
{
    private static readonly Dictionary<TaxYear, decimal> NoIncome = [];

    [Theory]
    [InlineData("2025-04-05", "2024-25")]
    [InlineData("2025-04-06", "2025-26")]
    [InlineData("2099-12-31", "2099-00")]
    public void TaxYear_TurnsOnTheSixthOfApril(string date, string year)
    {
        Assert.Equal(year, TaxYear.Of(Day(date)).ToString());
        Assert.Equal(TaxYear.Of(Day(date)), TaxYear.Parse(year));
    }

    [Theory]
    [InlineData("2024-26")]
    [InlineData("2024/25")]
    [InlineData("24-25")]
    public void TaxYear_RefusesAnythingElse(string text) => Assert.Throws<CgtException>(() => TaxYear.Parse(text));

    [Fact]
    public void RatesChange_OnTheDayOfTheBudget()
    {
        var income = new Dictionary<TaxYear, decimal> { [new(2024)] = 60_000m };
        decimal Tax(string date) => YearCalculator.Calculate([Sale(date, 13_000)], income).Single().Tax.Highest;

        Assert.Equal(2_000m, Tax("2024-10-29"));
        Assert.Equal(2_400m, Tax("2024-10-30"));
    }

    [Fact]
    public void ExemptAmount_GoesAgainstTheDearerGains()
    {
        var year = YearCalculator.Calculate([Sale("2024-07-01", 10_000), Sale("2024-12-01", 10_000)], new Dictionary<TaxYear, decimal> { [new(2024)] = 60_000m }).Single();

        Assert.Equal((10_000m * 0.20m) + (7_000m * 0.24m), year.Tax.Highest);
    }

    [Fact]
    public void ThisYearsLosses_AreUsedEvenWhenTheyWasteTheExemptAmount()
    {
        var years = YearCalculator.Calculate([Sale("2024-07-01", 2_500), Sale("2024-08-01", -2_000)], NoIncome);

        Assert.Equal((500m, 0m), (years.Single().ExemptAmountUsed, years.Single().LossesCarriedForward));
    }

    [Fact]
    public void EarlierLosses_StopAtTheExemptAmount_AndTheRestIsKept()
    {
        var years = YearCalculator.Calculate([Sale("2023-07-01", -5_000), Sale("2025-07-01", 4_200)], NoIncome);

        Assert.Equal(["2023-24", "2024-25", "2025-26"], years.Select(y => y.Year.ToString()));
        Assert.Equal((1_200m, 0m, 3_800m), (years[2].EarlierLossesUsed, years[2].TaxableGain, years[2].LossesCarriedForward));
        Assert.True(years[2].MustReport); // no tax, but using an old loss has to be declared
        Assert.Equal(Day("2028-04-05"), years[0].Year.LastDayToClaimLoss);
    }

    [Fact]
    public void UnknownIncome_GivesARange()
    {
        var year = YearCalculator.Calculate([Sale("2025-07-01", 13_000)], NoIncome).Single();

        Assert.Equal(new TaxRange(1_800m, 2_400m), year.Tax);
        Assert.False(year.Tax.IsExact);
    }

    [Theory]
    [InlineData(50_000, false)]
    [InlineData(50_001, true)]
    public void BigSales_MustBeReported_EvenWithNoTax(int proceeds, bool report)
    {
        var disposals = Match([Buy("2020-01-06", 10, proceeds), Sell("2025-06-02", 10, proceeds)]).Disposals;

        Assert.Equal(report, YearCalculator.Calculate(disposals, NoIncome).Single().MustReport);
    }

    [Fact]
    public void AYearWithoutRates_IsRefused_NotGuessed() =>
        Assert.Contains("2027-28", Assert.Throws<CgtException>(() => YearCalculator.Calculate([Sale("2027-07-01", 100)], NoIncome)).Message, StringComparison.Ordinal);

    [Fact]
    public void Reliefs_AreSplitAsWellAsTheyCanBe()
    {
        // Every possible split, in steps of one unit, against the greedy answer.
        var windows = RateTable.For(new TaxYear(2024)).Windows;
        for (var early = 0; early <= 8; early++)
        {
            for (var late = 0; late <= 8; late++)
            {
                for (var deductions = 0; deductions <= early + late; deductions++)
                {
                    for (var band = 0; band <= 10; band++)
                    {
                        var best = decimal.MaxValue;
                        for (var offEarly = Math.Max(0, deductions - late); offEarly <= Math.Min(early, deductions); offEarly++)
                        {
                            var (e, l) = (early - offEarly, late - (deductions - offEarly));
                            for (var bandEarly = 0; bandEarly <= Math.Min(e, band); bandEarly++)
                            {
                                var bandLate = Math.Min(l, band - bandEarly);
                                best = Math.Min(best, (0.10m * bandEarly) + (0.20m * (e - bandEarly)) + (0.18m * bandLate) + (0.24m * (l - bandLate)));
                            }
                        }

                        Assert.Equal(best, ReliefAllocator.Allocate([new(windows[0], early), new(windows[1], late)], deductions, band).Sum(s => s.Tax));
                    }
                }
            }
        }
    }

    private static Disposal Sale(string date, decimal gain) =>
        new(X, Day(date), Quantity.One, 20_000m, [new MatchedPart(MatchRule.Pool, Quantity.One, null, 20_000m, 20_000m - gain)]);
}
