namespace Cgt.Domain;

/// <summary>Rates for gains made from a day onwards.</summary>
public sealed record RateWindow(DateOnly From, decimal Basic, decimal Higher);

public sealed record YearRules(TaxYear Year, decimal ExemptAmount, decimal BasicBand, decimal ReportingProceeds, IReadOnlyList<RateWindow> Windows)
{
    public RateWindow WindowFor(DateOnly date) => Windows.Last(w => w.From <= date);
}

/// <summary>
/// Shares only. Source: GOV.UK "Capital Gains Tax rates and allowances". Years are listed one by one, and a year that is
/// not listed is refused rather than guessed, because a future year always looks like the last one until a Budget.
/// </summary>
public static class RateTable
{
    private static readonly Dictionary<int, YearRules> Years = new[]
    {
        Year(2021, 12_300m, 49_200m),
        Year(2022, 12_300m, 49_200m),
        Year(2023, 6_000m, 50_000m),
        Year(2024, 3_000m, 50_000m),
        Year(2025, 3_000m, 50_000m),
        Year(2026, 3_000m, 50_000m),
    }.ToDictionary(y => y.Year.StartYear);

    public static YearRules For(TaxYear year) => Years.TryGetValue(year.StartYear, out var rules)
        ? rules
        : throw new CgtException($"There are no rates on file for {year}.");

    private static YearRules Year(int start, decimal exempt, decimal reporting)
    {
        var year = new TaxYear(start);
        var change = new DateOnly(2024, 10, 30); // the day of the Autumn Budget, in the middle of a tax year
        RateWindow[] windows = year.LastDay < change
            ? [new(year.FirstDay, 0.10m, 0.20m)]
            : year.FirstDay >= change
                ? [new(year.FirstDay, 0.18m, 0.24m)]
                : [new(year.FirstDay, 0.10m, 0.20m), new(change, 0.18m, 0.24m)];
        return new YearRules(year, exempt, 37_700m, reporting, windows);
    }
}
