using System.Globalization;

namespace MobileRating.Domain;

/// <summary>A calendar-month billing cycle in UK local time, written <c>yyyy-MM</c>.</summary>
public readonly record struct BillingCycle(int Year, int Month) : IComparable<BillingCycle>
{
    private static readonly TimeZoneInfo UkTime = TimeZoneInfo.FindSystemTimeZoneById("Europe/London");

    public static BillingCycle For(DateTimeOffset instant)
    {
        var local = TimeZoneInfo.ConvertTime(instant, UkTime);
        return new BillingCycle(local.Year, local.Month);
    }

    /// <summary>The UK calendar date of an instant (used for EU daily passes, which run midnight to midnight UK time).</summary>
    public static DateOnly UkDate(DateTimeOffset instant) => DateOnly.FromDateTime(TimeZoneInfo.ConvertTime(instant, UkTime).DateTime);

    public static bool TryParse(string? text, out BillingCycle cycle)
    {
        cycle = default;
        if (text is null || !DateTime.TryParseExact(text, "yyyy-MM", CultureInfo.InvariantCulture, DateTimeStyles.None, out var d))
        {
            return false;
        }

        cycle = new BillingCycle(d.Year, d.Month);
        return true;
    }

    public static BillingCycle Parse(string text) =>
        TryParse(text, out var c) ? c : throw new FormatException($"'{text}' is not a billing cycle (expected yyyy-MM).");

    public DateOnly FirstDay => new(Year, Month, 1);

    public int Days => DateTime.DaysInMonth(Year, Month);

    public BillingCycle Next() => Month == 12 ? new BillingCycle(Year + 1, 1) : new BillingCycle(Year, Month + 1);

    public int CompareTo(BillingCycle other) => (Year * 12 + Month).CompareTo(other.Year * 12 + other.Month);

    public static bool operator <(BillingCycle a, BillingCycle b) => a.CompareTo(b) < 0;

    public static bool operator >(BillingCycle a, BillingCycle b) => a.CompareTo(b) > 0;

    public static bool operator <=(BillingCycle a, BillingCycle b) => a.CompareTo(b) <= 0;

    public static bool operator >=(BillingCycle a, BillingCycle b) => a.CompareTo(b) >= 0;

    public override string ToString() => string.Create(CultureInfo.InvariantCulture, $"{Year:D4}-{Month:D2}");
}
