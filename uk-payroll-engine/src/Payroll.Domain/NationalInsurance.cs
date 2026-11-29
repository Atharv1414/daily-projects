namespace Payroll.Domain;

/// <summary>
/// Class 1 NI category letters. Each fixes the employee's and the employer's rate in each slice of earnings.
/// </summary>
public enum NiCategory
{
    /// <summary>Standard.</summary>
    A,

    /// <summary>Married women and widows with a reduced-rate election.</summary>
    B,

    /// <summary>Over State Pension age: employer pays, employee does not.</summary>
    C,

    /// <summary>Apprentice under 25: employer relief up to the upper secondary threshold.</summary>
    H,

    /// <summary>Deferment: employee pays only the additional rate.</summary>
    J,

    /// <summary>Under 21: employer relief up to the upper secondary threshold.</summary>
    M,

    /// <summary>Under 21 with deferment.</summary>
    Z,

    /// <summary>Not liable at all (for example under 16).</summary>
    X,
}

public sealed record NiResult(
    NiCategory Category,
    decimal Earnings,
    decimal Employee,
    decimal Employer,
    decimal EarningsAtOrAboveLel,
    IReadOnlyList<string> Workings);

/// <summary>Per-category rates as data, so the calculation is one loop instead of eight special cases.</summary>
internal readonly record struct NiRates(decimal EmployeeMain, decimal EmployeeAbove, decimal EmployerToUst, decimal EmployerAbove);

/// <summary>
/// Class 1 NI by the exact-percentage method. Employees are assessed on each period alone (unlike PAYE);
/// directors use the annual earnings period, cumulatively, so a large bonus does not escape the main rate.
/// </summary>
public static class NiCalculator
{
    public static NiResult ForPeriod(NiCategory category, decimal earnings, PayFrequency frequency, TaxYearRules rules)
    {
        ArgumentNullException.ThrowIfNull(rules);
        return Calculate(category, earnings, rules.NiPerPeriod[frequency], rules);
    }

    /// <summary>Director's annual method: NI due on pay to date, less what was already deducted this year.</summary>
    public static NiResult ForDirector(
        NiCategory category, decimal earningsToDateIncludingThisPeriod, decimal employeeNiPaid, decimal employerNiPaid, TaxYearRules rules)
    {
        ArgumentNullException.ThrowIfNull(rules);
        var toDate = Calculate(category, earningsToDateIncludingThisPeriod, rules.NiAnnual, rules);
        var workings = toDate.Workings.Append($"director: annual NI £{toDate.Employee:N2} - paid £{employeeNiPaid:N2}").ToList();
        return toDate with
        {
            Employee = toDate.Employee - employeeNiPaid,
            Employer = toDate.Employer - employerNiPaid,
            Workings = workings,
        };
    }

    private static NiResult Calculate(NiCategory category, decimal earnings, NiThresholds t, TaxYearRules rules)
    {
        var rates = RatesFor(category, rules);
        var main = Slice(earnings, t.Pt, t.Uel);
        var above = Slice(earnings, t.Uel, decimal.MaxValue);
        var employerRelief = Slice(earnings, t.St, t.Ust);
        var employerAbove = Slice(earnings, t.Ust, decimal.MaxValue);

        var employee = Money.RoundNi((main * rates.EmployeeMain) + (above * rates.EmployeeAbove));
        var employer = Money.RoundNi((employerRelief * rates.EmployerToUst) + (employerAbove * rates.EmployerAbove));
        var workings = new List<string>
        {
            $"NI {category}: £{main:N2} at {Money.Percent(rates.EmployeeMain)} + £{above:N2} at {Money.Percent(rates.EmployeeAbove)} = £{employee:N2}",
            $"employer: £{employerRelief:N2} at {Money.Percent(rates.EmployerToUst)} + £{employerAbove:N2} at {Money.Percent(rates.EmployerAbove)} = £{employer:N2}",
        };

        // Earnings at or above the LEL build State Pension entitlement even when no NI is paid; RTI reports them.
        var atLel = earnings >= t.Lel ? earnings : 0m;
        return new NiResult(category, earnings, employee, employer, atLel, workings);
    }

    private static decimal Slice(decimal earnings, decimal from, decimal to) => Math.Max(0m, Math.Min(earnings, to) - from);

    private static NiRates RatesFor(NiCategory category, TaxYearRules r) => category switch
    {
        NiCategory.A => new(r.EmployeeMainRate, r.EmployeeAdditionalRate, r.EmployerRate, r.EmployerRate),
        NiCategory.B => new(r.EmployeeReducedRate, r.EmployeeAdditionalRate, r.EmployerRate, r.EmployerRate),
        NiCategory.C => new(0m, 0m, r.EmployerRate, r.EmployerRate),
        NiCategory.H or NiCategory.M => new(r.EmployeeMainRate, r.EmployeeAdditionalRate, 0m, r.EmployerRate),
        NiCategory.J => new(r.EmployeeAdditionalRate, r.EmployeeAdditionalRate, r.EmployerRate, r.EmployerRate),
        NiCategory.Z => new(r.EmployeeAdditionalRate, r.EmployeeAdditionalRate, 0m, r.EmployerRate),
        NiCategory.X => new(0m, 0m, 0m, 0m),
        _ => throw new ArgumentOutOfRangeException(nameof(category), category, null),
    };

    /// <summary>The category an employee should normally have, given their age on the pay date.</summary>
    public static NiCategory Suggest(int age, bool apprentice, int statePensionAge) => age switch
    {
        < 16 => NiCategory.X,
        _ when age >= statePensionAge => NiCategory.C,
        < 21 => NiCategory.M,
        < 25 when apprentice => NiCategory.H,
        _ => NiCategory.A,
    };
}
