namespace Payroll.Domain;

/// <summary>National Minimum Wage and National Living Wage hourly rates from 1 April 2025.</summary>
public static class MinimumWage
{
    public static decimal HourlyRate(int age, bool apprenticeInFirstYear) => age switch
    {
        _ when apprenticeInFirstYear => 7.55m,
        < 18 => 7.55m,
        < 21 => 10.00m,
        _ => 12.21m,
    };

    /// <summary>The least someone can be paid for a period, given their contracted weekly hours.</summary>
    public static decimal FloorForPeriod(decimal weeklyHours, int age, bool apprentice, PayFrequency frequency)
    {
        var weeks = frequency == PayFrequency.Monthly ? 52m / 12m : PayPeriods.WeeksPerPeriod(frequency);
        return Money.RoundPence(weeklyHours * weeks * HourlyRate(age, apprentice));
    }

    public static int AgeOn(DateOnly dateOfBirth, DateOnly on)
    {
        var age = on.Year - dateOfBirth.Year;
        return on < dateOfBirth.AddYears(age) ? age - 1 : age;
    }
}
