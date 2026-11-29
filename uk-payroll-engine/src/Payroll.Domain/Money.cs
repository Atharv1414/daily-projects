namespace Payroll.Domain;

/// <summary>
/// The rounding rules payroll software has to follow. They are not interchangeable: tax works on whole pounds of
/// taxable pay and truncates the tax to the penny, NI rounds to the nearest penny with half a penny going down,
/// and student loan deductions drop to the whole pound below.
/// </summary>
public static class Money
{
    /// <summary>Drops the pence: taxable pay to date is always a whole number of pounds.</summary>
    public static decimal TruncatePounds(decimal amount) => decimal.Truncate(amount);

    /// <summary>Drops anything below a penny, towards zero.</summary>
    public static decimal TruncatePence(decimal amount) => decimal.Truncate(amount * 100m) / 100m;

    /// <summary>Rounds up to the next penny (used for free pay, which is in the employee's favour).</summary>
    public static decimal CeilingPence(decimal amount) => decimal.Ceiling(amount * 100m) / 100m;

    /// <summary>Rounds up to the next whole pound (used for pro-rata band limits).</summary>
    public static decimal CeilingPounds(decimal amount) => decimal.Ceiling(amount);

    /// <summary>NI exact-percentage rounding: to the nearest penny, where exactly half a penny rounds down.</summary>
    public static decimal RoundNi(decimal amount)
    {
        var pence = amount * 100m;
        var whole = decimal.Floor(pence);
        return (pence - whole > 0.5m ? whole + 1m : whole) / 100m;
    }

    /// <summary>Ordinary banker-free rounding to the penny, used for pension contributions.</summary>
    public static decimal RoundPence(decimal amount) => decimal.Round(amount, 2, MidpointRounding.AwayFromZero);

    /// <summary>A rate as a short percentage for workings, e.g. 0.0185 becomes "1.85%".</summary>
    public static string Percent(decimal rate) =>
        (rate * 100m).ToString("0.##", System.Globalization.CultureInfo.InvariantCulture) + "%";

    public static decimal Clamp(decimal value, decimal min, decimal max) => Math.Min(Math.Max(value, min), max);
}
