namespace Payroll.Domain;

/// <summary>How the employee's contribution gets tax relief. Each changes which pay figures the deduction reduces.</summary>
public enum PensionMethod
{
    /// <summary>Deducted before tax: reduces taxable pay but not NI-able pay.</summary>
    NetPay,

    /// <summary>Deducted after tax at 80%; the scheme claims the basic-rate 20% from HMRC.</summary>
    ReliefAtSource,

    /// <summary>The employee gives up salary; the employer pays it in. Reduces both taxable and NI-able pay.</summary>
    SalarySacrifice,
}

/// <summary>The worker categories in the Pensions Act 2008. Only eligible jobholders are enrolled automatically.</summary>
public enum WorkerCategory
{
    EligibleJobholder,
    NonEligibleJobholder,
    EntitledWorker,
    NotAssessed,
}

public sealed record PensionScheme(
    string Name,
    PensionMethod Method,
    decimal EmployeeRate,
    decimal EmployerRate,
    bool QualifyingEarningsBasis = true);

public sealed record PensionMembership(PensionScheme Scheme, bool OptedOut, bool OptedIn);

public sealed record PensionResult(
    WorkerCategory Category,
    bool Contributing,
    decimal PensionableEarnings,
    decimal EmployeeDeduction,
    decimal EmployeeGrossContribution,
    decimal EmployerContribution,
    decimal TaxRelief,
    IReadOnlyList<string> Workings);

public static class PensionCalculator
{
    /// <summary>The auto-enrolment test, made every pay period on that period's qualifying earnings.</summary>
    public static WorkerCategory Assess(int age, decimal earnings, PayFrequency frequency, TaxYearRules rules)
    {
        ArgumentNullException.ThrowIfNull(rules);
        var t = rules.AutoEnrolment[frequency];
        if (age is < 16 or >= 75)
        {
            return WorkerCategory.NotAssessed;
        }

        if (age >= 22 && age < rules.StatePensionAge && earnings > t.Trigger)
        {
            return WorkerCategory.EligibleJobholder;
        }

        return earnings > t.LowerQualifying ? WorkerCategory.NonEligibleJobholder : WorkerCategory.EntitledWorker;
    }

    public static PensionResult Calculate(
        PensionMembership? membership, int age, decimal earnings, PayFrequency frequency, TaxRegime regime, TaxYearRules rules)
    {
        ArgumentNullException.ThrowIfNull(rules);
        var category = Assess(age, earnings, frequency, rules);
        var workings = new List<string> { $"auto-enrolment: {category}" };

        // Eligible jobholders are in unless they opted out; anyone else only if they asked to join.
        var inScheme = membership is not null && !membership.OptedOut
            && (category == WorkerCategory.EligibleJobholder || membership.OptedIn);
        if (!inScheme || membership is null)
        {
            workings.Add(membership?.OptedOut == true ? "opted out: no contributions" : "not a member");
            return new PensionResult(category, false, 0m, 0m, 0m, 0m, 0m, workings);
        }

        var scheme = membership.Scheme;
        var t = rules.AutoEnrolment[frequency];
        var pensionable = scheme.QualifyingEarningsBasis
            ? Money.Clamp(earnings, t.LowerQualifying, t.UpperQualifying) - t.LowerQualifying
            : earnings;

        // Non-eligible jobholders who opt in must get the employer minimum; entitled workers need not.
        var employerRate = category == WorkerCategory.EntitledWorker ? 0m : Math.Max(scheme.EmployerRate, rules.EmployerMinimumPensionRate);
        var employeeGross = Money.RoundPence(pensionable * scheme.EmployeeRate);
        var employer = Money.RoundPence(pensionable * employerRate);
        var relief = scheme.Method == PensionMethod.ReliefAtSource ? Money.RoundPence(employeeGross * rules.BasicRate(TaxRegime.RestOfUk)) : 0m;
        var deduction = employeeGross - relief;

        if (scheme.Method == PensionMethod.SalarySacrifice)
        {
            // The sacrificed amount is no longer the employee's pay, so it shows as an employer contribution.
            employer += employeeGross;
            deduction = 0m;
        }

        if (scheme.Method == PensionMethod.ReliefAtSource && regime == TaxRegime.Scotland)
        {
            workings.Add("relief at source in Scotland: scheme still claims 20%; starter-rate taxpayers are not clawed back");
        }

        workings.Add($"{scheme.Name} ({scheme.Method}): pensionable £{pensionable:N2}, employee {Money.Percent(scheme.EmployeeRate)} = £{employeeGross:N2}, employer £{employer:N2}");
        return new PensionResult(category, true, pensionable, deduction, employeeGross, employer, relief, workings);
    }

    /// <summary>
    /// Salary sacrifice cannot take pay below National Minimum Wage. The caller supplies the floor for the hours
    /// worked; this returns how much of the sacrifice can actually be made.
    /// </summary>
    public static decimal CapSacrifice(decimal grossBeforeSacrifice, decimal requested, decimal minimumWageFloor) =>
        Math.Max(0m, Math.Min(requested, grossBeforeSacrifice - minimumWageFloor));
}
