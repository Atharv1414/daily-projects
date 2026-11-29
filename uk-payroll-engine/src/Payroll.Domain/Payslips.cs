namespace Payroll.Domain;

public enum PayElementKind
{
    Salary,
    Overtime,
    Bonus,
    Commission,

    /// <summary>A negative element, e.g. unpaid leave.</summary>
    Deduction,
}

public sealed record PayElement(PayElementKind Kind, string Description, decimal Amount);

/// <summary>Running totals for one employment in one tax year. Immutable; each payslip produces the next one.</summary>
public sealed record YearToDate(
    decimal Gross = 0m,
    decimal TaxablePay = 0m,
    decimal Tax = 0m,
    decimal NiableEarnings = 0m,
    decimal EmployeeNi = 0m,
    decimal EmployerNi = 0m,
    decimal StudentLoan = 0m,
    decimal PostgraduateLoan = 0m,
    decimal EmployeePension = 0m,
    decimal EmployerPension = 0m)
{
    public static YearToDate Zero { get; } = new();

    public YearToDate Add(Payslip slip)
    {
        ArgumentNullException.ThrowIfNull(slip);
        return new YearToDate(
            Gross + slip.Gross,
            TaxablePay + slip.TaxablePay,
            Tax + slip.Tax,
            NiableEarnings + slip.NiableEarnings,
            EmployeeNi + slip.EmployeeNi,
            EmployerNi + slip.EmployerNi,
            StudentLoan + slip.StudentLoan,
            PostgraduateLoan + slip.PostgraduateLoan,
            EmployeePension + slip.EmployeePension,
            EmployerPension + slip.EmployerPension);
    }
}

/// <summary>Pay and tax from an earlier job this tax year, from the starter's P45. Only PAYE uses it.</summary>
public sealed record PreviousEmployment(decimal TaxablePay, decimal Tax);

public sealed record PayslipInput
{
    public required string EmployeeRef { get; init; }

    public required PayPeriod Period { get; init; }

    public required TaxCode TaxCode { get; init; }

    public required NiCategory NiCategory { get; init; }

    public required int Age { get; init; }

    public required IReadOnlyList<PayElement> Elements { get; init; }

    public YearToDate YearToDate { get; init; } = YearToDate.Zero;

    public PreviousEmployment? Previous { get; init; }

    public bool IsDirector { get; init; }

    public IReadOnlyCollection<StudentLoanType> StudentLoans { get; init; } = [];

    public PensionMembership? Pension { get; init; }

    /// <summary>National Minimum Wage for the hours worked this period; salary sacrifice cannot cut pay below it.</summary>
    public decimal MinimumWageFloor { get; init; }
}

public sealed record Payslip
{
    public required string EmployeeRef { get; init; }

    public required PayPeriod Period { get; init; }

    public required string TaxCode { get; init; }

    public required NiCategory NiCategory { get; init; }

    public required decimal Gross { get; init; }

    public required decimal SalarySacrifice { get; init; }

    public required decimal TaxablePay { get; init; }

    public required decimal Tax { get; init; }

    public required decimal NiableEarnings { get; init; }

    public required decimal EmployeeNi { get; init; }

    public required decimal EmployerNi { get; init; }

    public required decimal StudentLoan { get; init; }

    public required decimal PostgraduateLoan { get; init; }

    public required decimal EmployeePension { get; init; }

    public required decimal EmployerPension { get; init; }

    public required WorkerCategory WorkerCategory { get; init; }

    public required bool RegulatoryLimitApplied { get; init; }

    public required decimal NetPay { get; init; }

    public required YearToDate YearToDateAfter { get; init; }

    public required IReadOnlyList<string> Workings { get; init; }

    /// <summary>What the employer owes HMRC for this slip, before Employment Allowance.</summary>
    public decimal HmrcLiability => Tax + EmployeeNi + EmployerNi + StudentLoan + PostgraduateLoan;

    /// <summary>Total cost of employing this person this period.</summary>
    public decimal EmployerCost => Gross + EmployerNi + EmployerPension;
}

/// <summary>
/// Turns one employee's pay for one period into a payslip. The order matters and is the main thing this class
/// encodes: salary sacrifice comes off first (it reduces both tax and NI), a net-pay pension comes off before tax
/// only, student loans use NI-able pay, and relief-at-source pensions come off after everything else.
/// </summary>
public static class PayslipCalculator
{
    public static Payslip Calculate(PayslipInput input, TaxYearRules rules)
    {
        ArgumentNullException.ThrowIfNull(input);
        ArgumentNullException.ThrowIfNull(rules);
        if (input.Period.Year != rules.Year)
        {
            throw new PayrollException($"Rules for {rules.Year} cannot calculate {input.Period}.");
        }

        if (input.Age is < 0 or > 120)
        {
            throw new PayrollException($"Age {input.Age} is not plausible.");
        }

        var frequency = input.Period.Frequency;
        var gross = input.Elements.Sum(e => e.Amount);
        if (gross < 0m)
        {
            throw new PayrollException($"Gross pay for {input.EmployeeRef} is negative (£{gross:N2}); correct the elements.");
        }

        var workings = new List<string> { $"gross £{gross:N2} from {input.Elements.Count} element(s)" };

        var pension = PensionCalculator.Calculate(input.Pension, input.Age, gross, frequency, input.TaxCode.Regime, rules);
        workings.AddRange(pension.Workings);

        var method = input.Pension?.Scheme.Method;
        var sacrifice = 0m;
        var employerPension = pension.EmployerContribution;
        if (pension.Contributing && method == PensionMethod.SalarySacrifice)
        {
            sacrifice = PensionCalculator.CapSacrifice(gross, pension.EmployeeGrossContribution, input.MinimumWageFloor);
            employerPension -= pension.EmployeeGrossContribution - sacrifice;
            if (sacrifice < pension.EmployeeGrossContribution)
            {
                workings.Add($"sacrifice capped at £{sacrifice:N2} to keep pay above National Minimum Wage");
            }
        }

        var niable = gross - sacrifice;
        var netPayPension = pension.Contributing && method == PensionMethod.NetPay ? pension.EmployeeDeduction : 0m;
        var taxable = niable - netPayPension;

        var previous = input.Previous ?? new PreviousEmployment(0m, 0m);
        var paye = PayeCalculator.Calculate(
            new PayeInput(input.TaxCode, input.Period, taxable, input.YearToDate.TaxablePay + previous.TaxablePay, input.YearToDate.Tax + previous.Tax),
            rules);
        workings.AddRange(paye.Workings);

        var ni = input.IsDirector
            ? NiCalculator.ForDirector(input.NiCategory, input.YearToDate.NiableEarnings + niable, input.YearToDate.EmployeeNi, input.YearToDate.EmployerNi, rules)
            : NiCalculator.ForPeriod(input.NiCategory, niable, frequency, rules);
        workings.AddRange(ni.Workings);

        var loans = StudentLoanCalculator.Calculate(input.StudentLoans, niable, frequency, rules);
        workings.AddRange(loans.Workings);

        var rasPension = pension.Contributing && method == PensionMethod.ReliefAtSource ? pension.EmployeeDeduction : 0m;
        var employeePension = netPayPension + rasPension;
        var net = niable - paye.Tax - ni.Employee - loans.Total - employeePension;
        workings.Add($"net £{net:N2}");

        var slip = new Payslip
        {
            EmployeeRef = input.EmployeeRef,
            Period = input.Period,
            TaxCode = input.TaxCode.Text,
            NiCategory = input.NiCategory,
            Gross = gross,
            SalarySacrifice = sacrifice,
            TaxablePay = taxable,
            Tax = paye.Tax,
            NiableEarnings = niable,
            EmployeeNi = ni.Employee,
            EmployerNi = ni.Employer,
            StudentLoan = loans.Undergraduate,
            PostgraduateLoan = loans.Postgraduate,
            EmployeePension = employeePension,
            EmployerPension = employerPension,
            WorkerCategory = pension.Category,
            RegulatoryLimitApplied = paye.RegulatoryLimitApplied,
            NetPay = net,
            YearToDateAfter = YearToDate.Zero,
            Workings = workings,
        };
        return slip with { YearToDateAfter = input.YearToDate.Add(slip) };
    }
}
