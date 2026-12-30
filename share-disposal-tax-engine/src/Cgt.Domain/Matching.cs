namespace Cgt.Domain;

public enum MatchRule
{
    SameDay,
    ThirtyDay,
    Pool,
}

/// <summary>Part of a sale and the cost the law pairs it with.</summary>
/// <param name="Quantity">In shares as they were on the day of the sale.</param>
/// <param name="AcquiredOn">The purchase it is paired with; null for the pool.</param>
public sealed record MatchedPart(MatchRule Rule, Quantity Quantity, DateOnly? AcquiredOn, decimal Proceeds, decimal Cost)
{
    public decimal Gain => Proceeds - Cost;
}

/// <summary>Everything sold in one security on one day, which the law treats as a single sale.</summary>
public sealed record Disposal(string Security, DateOnly Date, Quantity Quantity, decimal Proceeds, IReadOnlyList<MatchedPart> Parts)
{
    public decimal Cost => Parts.Sum(p => p.Cost);

    public decimal Gain => Proceeds - Cost;

    public TaxYear Year => TaxYear.Of(Date);

    /// <summary>The first day on which a new purchase can no longer change this figure.</summary>
    public DateOnly SettledFrom => Date.AddDays(SecurityMatcher.WindowDays + 1);

    /// <summary>Until then, a purchase of the same shares would be matched back to this sale.</summary>
    public bool IsProvisionalOn(DateOnly day) => day < SettledFrom
        && Parts.Any(p => p.Rule == MatchRule.Pool);
}

/// <summary>What is left in the Section 104 pool.</summary>
public sealed record Holding(string Security, Quantity Quantity, decimal Cost)
{
    public decimal AverageCost => Quantity.IsZero ? 0m : Cost / Quantity.ToDecimal();
}

public sealed record SecurityResult(string Security, IReadOnlyList<Disposal> Disposals, Holding Holding, decimal CostAdjustments);

/// <summary>Switches for showing what goes wrong without a rule. Real calculations use <see cref="Law"/>.</summary>
public sealed record MatchingRules(bool ThirtyDay, bool Distributions)
{
    public static MatchingRules Law { get; } = new(true, true);
}
