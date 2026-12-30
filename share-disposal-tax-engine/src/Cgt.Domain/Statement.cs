namespace Cgt.Domain;

/// <summary>One person's whole position: every sale, every tax year and what they still hold.</summary>
public sealed record Statement(
    IReadOnlyList<Disposal> Disposals,
    IReadOnlyList<YearResult> Years,
    IReadOnlyList<Holding> Holdings)
{
    /// <summary>All general accounts are one pool in law, whichever broker they are with. ISAs and pensions are left out altogether.</summary>
    public static Statement For(Ledger ledger, IReadOnlyDictionary<TaxYear, decimal> incomes, MatchingRules? rules = null, decimal lossesBroughtForward = 0m)
    {
        var actions = ledger.Actions.ToLookup(a => a.Security, StringComparer.Ordinal);
        var results = ledger.Trades
            .Where(t => t.Wrapper == Wrapper.General)
            .GroupBy(t => t.Security, StringComparer.Ordinal)
            .OrderBy(g => g.Key, StringComparer.Ordinal)
            .Select(g => SecurityMatcher.Match(g.Key, g, actions[g.Key], rules))
            .ToList();
        return From(results, incomes, lossesBroughtForward);
    }

    public static Statement From(IReadOnlyList<SecurityResult> results, IReadOnlyDictionary<TaxYear, decimal> incomes, decimal lossesBroughtForward = 0m)
    {
        var disposals = results.SelectMany(r => r.Disposals).OrderBy(d => d.Date).ThenBy(d => d.Security, StringComparer.Ordinal).ToList();
        return new Statement(
            disposals,
            YearCalculator.Calculate(disposals, incomes, lossesBroughtForward),
            [.. results.Select(r => r.Holding).Where(h => !h.Quantity.IsZero)]);
    }

    public YearResult? Year(TaxYear year) => Years.FirstOrDefault(y => y.Year == year);
}
