namespace Payroll.Domain;

public enum PayFrequency
{
    Weekly,
    Fortnightly,
    FourWeekly,
    Monthly,
}

/// <summary>A UK tax year, named by the calendar year it starts in (2025 is 6 April 2025 to 5 April 2026).</summary>
public readonly record struct TaxYear(int StartYear)
{
    public DateOnly FirstDay => new(StartYear, 4, 6);

    public DateOnly LastDay => new(StartYear + 1, 4, 5);

    public static TaxYear Containing(DateOnly date) =>
        date < new DateOnly(date.Year, 4, 6) ? new TaxYear(date.Year - 1) : new TaxYear(date.Year);

    public override string ToString() => $"{StartYear}/{(StartYear + 1) % 100:00}";
}

/// <summary>One pay period of a tax year, e.g. month 7 or week 53.</summary>
public readonly record struct PayPeriod(TaxYear Year, PayFrequency Frequency, int Number)
{
    /// <summary>
    /// Week 53 (and fortnight 27, four-week period 14) happens when the year has an extra pay day. HMRC says it is
    /// taxed on a non-cumulative "week 1" basis so the extra period does not get a 53rd share of the allowance.
    /// </summary>
    public bool IsExtraPeriod => Number > PayPeriods.PeriodsPerYear(Frequency);

    /// <summary>First day of the period. Monthly periods run 6th to 5th; weekly ones count seven-day blocks.</summary>
    public DateOnly StartDate => Frequency == PayFrequency.Monthly
        ? Year.FirstDay.AddMonths(Number - 1)
        : Year.FirstDay.AddDays((Number - 1) * 7 * PayPeriods.WeeksPerPeriod(Frequency));

    public DateOnly EndDate
    {
        get
        {
            var end = Frequency == PayFrequency.Monthly
                ? StartDate.AddMonths(1).AddDays(-1)
                : StartDate.AddDays((7 * PayPeriods.WeeksPerPeriod(Frequency)) - 1);
            return end > Year.LastDay ? Year.LastDay : end;
        }
    }

    public override string ToString() => $"{Year} {PayPeriods.Label(Frequency)} {Number}";
}

public static class PayPeriods
{
    public static int PeriodsPerYear(PayFrequency frequency) => frequency switch
    {
        PayFrequency.Weekly => 52,
        PayFrequency.Fortnightly => 26,
        PayFrequency.FourWeekly => 13,
        PayFrequency.Monthly => 12,
        _ => throw new ArgumentOutOfRangeException(nameof(frequency), frequency, null),
    };

    /// <summary>How many weeks a period covers, used to scale weekly thresholds for multi-week periods.</summary>
    public static int WeeksPerPeriod(PayFrequency frequency) => frequency switch
    {
        PayFrequency.Weekly => 1,
        PayFrequency.Fortnightly => 2,
        PayFrequency.FourWeekly => 4,
        PayFrequency.Monthly => 0,
        _ => throw new ArgumentOutOfRangeException(nameof(frequency), frequency, null),
    };

    public static string Label(PayFrequency frequency) => frequency switch
    {
        PayFrequency.Weekly => "week",
        PayFrequency.Fortnightly => "fortnight",
        PayFrequency.FourWeekly => "4-week period",
        PayFrequency.Monthly => "month",
        _ => throw new ArgumentOutOfRangeException(nameof(frequency), frequency, null),
    };

    /// <summary>
    /// The period a pay date falls in. Tax months run from the 6th to the 5th; tax weeks count seven-day blocks
    /// from 6 April, so 5 April (and 4 April in a leap year) lands in week 53. Multi-week periods group tax weeks.
    /// </summary>
    public static PayPeriod ForPayDate(DateOnly payDate, PayFrequency frequency)
    {
        var year = TaxYear.Containing(payDate);
        if (frequency == PayFrequency.Monthly)
        {
            var monthsSinceApril = ((payDate.Year - year.StartYear) * 12) + payDate.Month - 4;
            var number = payDate.Day >= 6 ? monthsSinceApril + 1 : monthsSinceApril;
            return new PayPeriod(year, frequency, number);
        }

        var week = ((payDate.DayNumber - year.FirstDay.DayNumber) / 7) + 1;
        var weeks = WeeksPerPeriod(frequency);
        return new PayPeriod(year, frequency, ((week - 1) / weeks) + 1);
    }

    public static PayPeriod Create(TaxYear year, PayFrequency frequency, int number)
    {
        var max = PeriodsPerYear(frequency) + 1;
        if (number < 1 || number > max)
        {
            throw new PayrollException($"Period {number} is outside 1..{max} for {Label(frequency)}ly pay.");
        }

        return new PayPeriod(year, frequency, number);
    }
}

/// <summary>A rule broken by the caller: bad input, a disallowed state change, or rules missing for a year.</summary>
public sealed class PayrollException(string message) : Exception(message);
