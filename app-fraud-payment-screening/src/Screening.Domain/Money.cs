using System.Globalization;

namespace Screening.Domain;

/// <summary>Sterling held as whole pence, so sums and comparisons never pick up floating-point drift.</summary>
public readonly record struct Money(long Pence) : IComparable<Money>
{
    public static Money Zero => new(0);

    public static Money FromPounds(decimal pounds) => new((long)Math.Round(pounds * 100m, MidpointRounding.AwayFromZero));

    public decimal Pounds => Pence / 100m;

    public static Money operator +(Money a, Money b) => new(checked(a.Pence + b.Pence));

    public static Money operator -(Money a, Money b) => new(checked(a.Pence - b.Pence));

    public static bool operator <(Money a, Money b) => a.Pence < b.Pence;

    public static bool operator >(Money a, Money b) => a.Pence > b.Pence;

    public static bool operator <=(Money a, Money b) => a.Pence <= b.Pence;

    public static bool operator >=(Money a, Money b) => a.Pence >= b.Pence;

    public static Money Min(Money a, Money b) => a <= b ? a : b;

    public static Money Max(Money a, Money b) => a >= b ? a : b;

    /// <summary>Splits an amount into shares in proportion to the weights, putting any odd pence on the largest share.</summary>
    public static IReadOnlyList<Money> Allocate(Money total, IReadOnlyList<long> weights)
    {
        ArgumentNullException.ThrowIfNull(weights);
        if (weights.Count == 0 || weights.Any(w => w < 0) || weights.Sum() == 0)
        {
            throw new ArgumentException("Weights must be non-negative and not all zero.", nameof(weights));
        }

        var sum = weights.Sum();
        var shares = weights.Select(w => (long)(total.Pence * (decimal)w / sum)).ToArray();
        var remainder = total.Pence - shares.Sum();
        var largest = Array.IndexOf(shares, shares.Max());
        shares[largest] += remainder;
        return [.. shares.Select(p => new Money(p))];
    }

    public int CompareTo(Money other) => Pence.CompareTo(other.Pence);

    public override string ToString() => Pounds.ToString("£#,##0.00", CultureInfo.InvariantCulture);
}
