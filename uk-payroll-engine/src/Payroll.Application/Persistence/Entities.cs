using Payroll.Domain;

namespace Payroll.Application.Persistence;

public sealed class PensionSchemeRow
{
    public int Id { get; set; }

    public required string Name { get; set; }

    public PensionMethod Method { get; set; }

    public decimal EmployeeRate { get; set; }

    public decimal EmployerRate { get; set; }

    public bool QualifyingEarningsBasis { get; set; } = true;

    public PensionScheme ToDomain() => new(Name, Method, EmployeeRate, EmployerRate, QualifyingEarningsBasis);
}

public sealed class EmployeeRow
{
    public int Id { get; set; }

    /// <summary>The employer's own reference, unique, shown on payslips.</summary>
    public required string PayrollNumber { get; set; }

    public required string FullName { get; set; }

    public DateOnly DateOfBirth { get; set; }

    public required string NiNumber { get; set; }

    public required string TaxCode { get; set; }

    public NiCategory NiCategory { get; set; }

    public bool IsDirector { get; set; }

    public bool IsApprentice { get; set; }

    public PayFrequency Frequency { get; set; }

    public decimal AnnualSalary { get; set; }

    public decimal WeeklyHours { get; set; }

    /// <summary>Comma-separated plan names; a list column is not worth a join table here.</summary>
    public string StudentLoans { get; set; } = "";

    public int? PensionSchemeId { get; set; }

    public PensionSchemeRow? PensionScheme { get; set; }

    public bool PensionOptedOut { get; set; }

    public bool PensionOptedIn { get; set; }

    public DateOnly StartDate { get; set; }

    public DateOnly? LeaveDate { get; set; }

    /// <summary>From the P45, for the tax year the employee started in.</summary>
    public decimal PreviousTaxablePay { get; set; }

    public decimal PreviousTax { get; set; }

    public int PreviousEmploymentTaxYear { get; set; }

    /// <summary>Optimistic concurrency token, incremented on every change.</summary>
    public int Version { get; set; }

    public IReadOnlyCollection<StudentLoanType> LoanPlans() =>
        [.. StudentLoans.Split(',', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
            .Select(Enum.Parse<StudentLoanType>)];
}

public enum RunStatus
{
    Draft,
    Calculated,
    Approved,
    Finalised,
}

public sealed class PayrollRunRow
{
    public Guid Id { get; set; }

    public int TaxYear { get; set; }

    public PayFrequency Frequency { get; set; }

    public int Period { get; set; }

    public DateOnly PayDate { get; set; }

    public RunStatus Status { get; set; }

    public required string IdempotencyKey { get; set; }

    public required string CreatedBy { get; set; }

    public string? CalculatedBy { get; set; }

    public string? ApprovedBy { get; set; }

    public DateTimeOffset CreatedAt { get; set; }

    public DateTimeOffset? FinalisedAt { get; set; }

    public int Version { get; set; }

    public PayPeriod PayPeriod => new(new TaxYear(TaxYear), Frequency, Period);
}

public sealed class PayAdjustmentRow
{
    public int Id { get; set; }

    public Guid RunId { get; set; }

    public int EmployeeId { get; set; }

    public PayElementKind Kind { get; set; }

    public required string Description { get; set; }

    public decimal Amount { get; set; }
}

public sealed class PayslipRow
{
    public int Id { get; set; }

    public Guid RunId { get; set; }

    public int EmployeeId { get; set; }

    public required string PayrollNumber { get; set; }

    public required string TaxCode { get; set; }

    public NiCategory NiCategory { get; set; }

    public WorkerCategory WorkerCategory { get; set; }

    public decimal Gross { get; set; }

    public decimal SalarySacrifice { get; set; }

    public decimal TaxablePay { get; set; }

    public decimal Tax { get; set; }

    public decimal NiableEarnings { get; set; }

    public decimal EmployeeNi { get; set; }

    public decimal EmployerNi { get; set; }

    public decimal StudentLoan { get; set; }

    public decimal PostgraduateLoan { get; set; }

    public decimal EmployeePension { get; set; }

    public decimal EmployerPension { get; set; }

    public decimal NetPay { get; set; }

    public bool RegulatoryLimitApplied { get; set; }

    /// <summary>The calculation trace, one line per step, joined with newlines.</summary>
    public required string Workings { get; set; }

    public static PayslipRow From(Guid runId, int employeeId, Payslip slip)
    {
        ArgumentNullException.ThrowIfNull(slip);
        return new PayslipRow
        {
            RunId = runId,
            EmployeeId = employeeId,
            PayrollNumber = slip.EmployeeRef,
            TaxCode = slip.TaxCode,
            NiCategory = slip.NiCategory,
            WorkerCategory = slip.WorkerCategory,
            Gross = slip.Gross,
            SalarySacrifice = slip.SalarySacrifice,
            TaxablePay = slip.TaxablePay,
            Tax = slip.Tax,
            NiableEarnings = slip.NiableEarnings,
            EmployeeNi = slip.EmployeeNi,
            EmployerNi = slip.EmployerNi,
            StudentLoan = slip.StudentLoan,
            PostgraduateLoan = slip.PostgraduateLoan,
            EmployeePension = slip.EmployeePension,
            EmployerPension = slip.EmployerPension,
            NetPay = slip.NetPay,
            RegulatoryLimitApplied = slip.RegulatoryLimitApplied,
            Workings = string.Join('\n', slip.Workings),
        };
    }
}

/// <summary>Year-to-date totals per employee per tax year, written only when a run is finalised.</summary>
public sealed class YearToDateRow
{
    public int EmployeeId { get; set; }

    public int TaxYear { get; set; }

    public decimal Gross { get; set; }

    public decimal TaxablePay { get; set; }

    public decimal Tax { get; set; }

    public decimal NiableEarnings { get; set; }

    public decimal EmployeeNi { get; set; }

    public decimal EmployerNi { get; set; }

    public decimal StudentLoan { get; set; }

    public decimal PostgraduateLoan { get; set; }

    public decimal EmployeePension { get; set; }

    public decimal EmployerPension { get; set; }

    /// <summary>The last period folded in; finalising the same period twice is refused by this, not by luck.</summary>
    public int LastPeriod { get; set; }

    public YearToDate ToDomain() => new(
        Gross, TaxablePay, Tax, NiableEarnings, EmployeeNi, EmployerNi, StudentLoan, PostgraduateLoan, EmployeePension, EmployerPension);

    public void Set(YearToDate ytd, int period)
    {
        ArgumentNullException.ThrowIfNull(ytd);
        (Gross, TaxablePay, Tax, NiableEarnings, EmployeeNi) = (ytd.Gross, ytd.TaxablePay, ytd.Tax, ytd.NiableEarnings, ytd.EmployeeNi);
        (EmployerNi, StudentLoan, PostgraduateLoan, EmployeePension, EmployerPension) =
            (ytd.EmployerNi, ytd.StudentLoan, ytd.PostgraduateLoan, ytd.EmployeePension, ytd.EmployerPension);
        LastPeriod = period;
    }
}

/// <summary>Who did what to which run, kept even when the run itself changes.</summary>
public sealed class AuditRow
{
    public long Id { get; set; }

    public Guid RunId { get; set; }

    public required string Action { get; set; }

    public required string Actor { get; set; }

    public DateTimeOffset At { get; set; }

    public string? Detail { get; set; }
}
