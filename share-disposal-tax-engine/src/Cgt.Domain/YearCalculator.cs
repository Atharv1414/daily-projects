namespace Cgt.Domain;

/// <summary>Gains taxed at one rate.</summary>
public sealed record TaxSlice(DateOnly RatesFrom, decimal Rate, decimal Amount)
{
    public decimal Tax => Rate * Amount;
}

/// <summary>Tax due, or the lowest and highest it can be when the person's income is not known yet.</summary>
public sealed record TaxRange(decimal Lowest, decimal Highest)
{
    public bool IsExact => Lowest == Highest;
}

public sealed record YearResult(
    TaxYear Year,
    IReadOnlyList<Disposal> Disposals,
    decimal Proceeds,
    decimal Gains,
    decimal Losses,
    decimal ExemptAmountUsed,
    decimal EarlierLossesUsed,
    decimal TaxableGain,
    decimal LossesCarriedForward,
    decimal? TaxableIncome,
    IReadOnlyList<TaxSlice> Slices,
    TaxRange Tax,
    bool MustReport)
{
    public decimal Net => Gains - Losses;
}

/// <summary>Turns a list of sales into tax, year after year, because an unused loss in one year changes the next.</summary>
public static class YearCalculator
{
    /// <param name="incomes">Taxable income after the Personal Allowance, by tax year. A year may be missing.</param>
    public static IReadOnlyList<YearResult> Calculate(
        IEnumerable<Disposal> disposals,
        IReadOnlyDictionary<TaxYear, decimal> incomes,
        decimal lossesBroughtForward = 0m)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(lossesBroughtForward);
        var byYear = disposals.GroupBy(d => d.Year).ToDictionary(g => g.Key, g => g.OrderBy(d => d.Date).ThenBy(d => d.Security, StringComparer.Ordinal).ToList());
        if (byYear.Count == 0)
        {
            return [];
        }

        var results = new List<YearResult>();
        var last = byYear.Keys.Max();
        for (var year = byYear.Keys.Min(); year <= last; year = year.Next())
        {
            var result = Year(RateTable.For(year), byYear.GetValueOrDefault(year) ?? [], incomes.TryGetValue(year, out var income) ? income : null, lossesBroughtForward);
            lossesBroughtForward = result.LossesCarriedForward;
            results.Add(result);
        }

        return results;
    }

    private static YearResult Year(YearRules rules, List<Disposal> disposals, decimal? income, decimal broughtForward)
    {
        var gains = disposals.Where(d => d.Gain > 0).Sum(d => d.Gain);
        var losses = -disposals.Where(d => d.Gain < 0).Sum(d => d.Gain);

        // This year's losses must be used first, even when they only waste the exempt amount. Older losses may stop at it.
        var net = gains - losses;
        var afterLosses = Math.Max(0m, net);
        var exempt = Math.Min(rules.ExemptAmount, afterLosses);
        var earlier = Math.Min(broughtForward, afterLosses - exempt);
        var taxable = afterLosses - exempt - earlier;

        var buckets = rules.Windows
            .Select(w => new ReliefAllocator.Bucket(w, disposals.Where(d => d.Gain > 0 && rules.WindowFor(d.Date) == w).Sum(d => d.Gain)))
            .ToList();
        var deductions = Math.Min(gains, losses) + exempt + earlier;

        List<TaxSlice> Slices(decimal band) => ReliefAllocator.Allocate(buckets, deductions, band);
        static decimal Total(List<TaxSlice> slices) => decimal.Round(slices.Sum(s => s.Tax), 2, MidpointRounding.ToZero);

        var known = Slices(Math.Max(0m, rules.BasicBand - (income ?? 0m)));
        var tax = income is null
            ? new TaxRange(Total(known), Total(Slices(0m)))
            : new TaxRange(Total(known), Total(known));

        var proceeds = disposals.Sum(d => d.Proceeds);
        return new YearResult(
            rules.Year,
            disposals,
            proceeds,
            gains,
            losses,
            exempt,
            earlier,
            taxable,
            broughtForward - earlier + Math.Max(0m, -net),
            income,
            known,
            tax,
            taxable > 0 || earlier > 0 || proceeds > rules.ReportingProceeds);
    }
}
