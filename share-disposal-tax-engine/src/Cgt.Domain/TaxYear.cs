using System.Globalization;

namespace Cgt.Domain;

/// <summary>A UK tax year, 6 April to 5 April, named by the calendar year it starts in.</summary>
public readonly record struct TaxYear(int StartYear) : IComparable<TaxYear>
{
    public DateOnly FirstDay => new(StartYear, 4, 6);

    public DateOnly LastDay => new(StartYear + 1, 4, 5);

    /// <summary>A loss not claimed by this day is gone: four years after the end of the tax year.</summary>
    public DateOnly LastDayToClaimLoss => new(StartYear + 5, 4, 5);

    public static bool operator <(TaxYear left, TaxYear right) => left.CompareTo(right) < 0;

    public static bool operator >(TaxYear left, TaxYear right) => left.CompareTo(right) > 0;

    public static bool operator <=(TaxYear left, TaxYear right) => left.CompareTo(right) <= 0;

    public static bool operator >=(TaxYear left, TaxYear right) => left.CompareTo(right) >= 0;

    public static TaxYear Of(DateOnly date) => new(date >= new DateOnly(date.Year, 4, 6) ? date.Year : date.Year - 1);

    public static TaxYear Parse(string text) => TryParse(text, out var year)
        ? year
        : throw new CgtException($"'{text}' is not a tax year. Write it like 2024-25.");

    public static bool TryParse(string? text, out TaxYear year)
    {
        year = default;
        if (text is not { Length: 7 } || text[4] != '-'
            || !int.TryParse(text.AsSpan(0, 4), NumberStyles.None, CultureInfo.InvariantCulture, out var start)
            || !int.TryParse(text.AsSpan(5, 2), NumberStyles.None, CultureInfo.InvariantCulture, out var end)
            || (start + 1) % 100 != end)
        {
            return false;
        }

        year = new TaxYear(start);
        return true;
    }

    public TaxYear Next() => new(StartYear + 1);

    public int CompareTo(TaxYear other) => StartYear.CompareTo(other.StartYear);

    public override string ToString() => string.Create(CultureInfo.InvariantCulture, $"{StartYear}-{(StartYear + 1) % 100:00}");
}
