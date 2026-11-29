using Microsoft.EntityFrameworkCore;
using Payroll.Application.Employees;
using Payroll.Application.Persistence;
using Payroll.Domain;

namespace Payroll.Application.Reports;

/// <summary>One tax month on the employer payment record (P32): what is owed to HMRC by the 22nd of the next month.</summary>
public sealed record P32Month(
    int TaxMonth,
    decimal Paye,
    decimal StudentLoans,
    decimal EmployeeNi,
    decimal EmployerNi,
    decimal EmploymentAllowanceUsed,
    decimal AmountDue);

public sealed record P32Report(string TaxYear, IReadOnlyList<P32Month> Months, decimal EmploymentAllowanceRemaining, decimal TotalDue);

/// <summary>A preview of what an RTI Full Payment Submission would carry for one employee. Not a real HMRC message.</summary>
public sealed record FpsLine(
    string PayrollNumber,
    string TaxCode,
    NiCategory NiCategory,
    decimal TaxablePayThisPeriod,
    decimal TaxThisPeriod,
    decimal TaxablePayToDate,
    decimal TaxToDate,
    decimal EarningsAtOrAboveLel,
    decimal EmployeeNiThisPeriod,
    decimal EmployeeNiToDate,
    decimal StudentLoanToDate);

public sealed record PayslipView(
    string PayrollNumber,
    string Period,
    string TaxCode,
    NiCategory NiCategory,
    WorkerCategory WorkerCategory,
    decimal Gross,
    decimal SalarySacrifice,
    decimal TaxablePay,
    decimal Tax,
    decimal EmployeeNi,
    decimal EmployerNi,
    decimal StudentLoan,
    decimal PostgraduateLoan,
    decimal EmployeePension,
    decimal EmployerPension,
    decimal NetPay,
    bool RegulatoryLimitApplied,
    IReadOnlyList<string>? Workings);

public sealed class ReportService(PayrollDbContext db)
{
    /// <summary>
    /// The P32 groups finalised runs by the tax month of their pay date (weekly runs fold into months), then
    /// offsets Employment Allowance against employer NI month by month until the year's allowance is used.
    /// </summary>
    public async Task<P32Report> P32Async(int taxYear, CancellationToken ct = default)
    {
        var rules = RuleBook.For(new TaxYear(taxYear));
        var runs = await db.Runs.AsNoTracking().Where(r => r.TaxYear == taxYear && r.Status == RunStatus.Finalised)
            .Select(r => new { r.Id, r.PayDate }).ToListAsync(ct);
        var monthOf = runs.ToDictionary(r => r.Id, r => PayPeriods.ForPayDate(r.PayDate, PayFrequency.Monthly).Number);
        var ids = runs.Select(r => r.Id).ToList();

        // SQLite stores decimals as text, so the sums happen here rather than in SQL. See ARCHITECTURE.md.
        var slips = await db.Payslips.AsNoTracking().Where(p => ids.Contains(p.RunId))
            .Select(p => new { p.RunId, p.Tax, p.StudentLoan, p.PostgraduateLoan, p.EmployeeNi, p.EmployerNi })
            .ToListAsync(ct);

        var remaining = rules.EmploymentAllowance;
        var months = new List<P32Month>();
        foreach (var month in slips.GroupBy(s => monthOf[s.RunId]).OrderBy(g => g.Key))
        {
            var paye = month.Sum(s => s.Tax);
            var loans = month.Sum(s => s.StudentLoan + s.PostgraduateLoan);
            var employee = month.Sum(s => s.EmployeeNi);
            var employer = month.Sum(s => s.EmployerNi);
            var used = Math.Min(remaining, Math.Max(0m, employer));
            remaining -= used;
            months.Add(new P32Month(month.Key, paye, loans, employee, employer, used, paye + loans + employee + employer - used));
        }

        return new P32Report(new TaxYear(taxYear).ToString(), months, remaining, months.Sum(m => m.AmountDue));
    }

    public async Task<IReadOnlyList<FpsLine>> FpsPreviewAsync(Guid runId, CancellationToken ct = default)
    {
        var run = await db.Runs.AsNoTracking().SingleOrDefaultAsync(r => r.Id == runId, ct) ?? throw new NotFoundException($"Run {runId}");
        var rules = RuleBook.For(new TaxYear(run.TaxYear));
        var lel = rules.NiPerPeriod[run.Frequency].Lel;
        var slips = await db.Payslips.AsNoTracking().Where(p => p.RunId == runId).OrderBy(p => p.PayrollNumber).ToListAsync(ct);
        var ids = slips.Select(s => s.EmployeeId).ToList();
        var ytd = await db.YearToDate.AsNoTracking().Where(y => y.TaxYear == run.TaxYear && ids.Contains(y.EmployeeId))
            .ToDictionaryAsync(y => y.EmployeeId, ct);

        // Before finalising, "to date" is last period's total plus this slip; afterwards it is already included.
        var included = run.Status == RunStatus.Finalised;
        return [.. slips.Select(s =>
        {
            var y = ytd.GetValueOrDefault(s.EmployeeId)?.ToDomain() ?? YearToDate.Zero;
            var extra = included ? 0m : 1m;
            return new FpsLine(
                s.PayrollNumber, s.TaxCode, s.NiCategory, s.TaxablePay, s.Tax,
                y.TaxablePay + (extra * s.TaxablePay), y.Tax + (extra * s.Tax),
                s.NiableEarnings >= lel ? s.NiableEarnings : 0m, s.EmployeeNi, y.EmployeeNi + (extra * s.EmployeeNi),
                y.StudentLoan + y.PostgraduateLoan + (extra * (s.StudentLoan + s.PostgraduateLoan)));
        })];
    }

    public async Task<Page<PayslipView>> PayslipsAsync(Guid runId, int offset, int limit, CancellationToken ct = default)
    {
        limit = Math.Clamp(limit, 1, 500);
        offset = Math.Max(0, offset);
        var run = await db.Runs.AsNoTracking().SingleOrDefaultAsync(r => r.Id == runId, ct) ?? throw new NotFoundException($"Run {runId}");
        var query = db.Payslips.AsNoTracking().Where(p => p.RunId == runId);
        var total = await query.CountAsync(ct);
        var rows = await query.OrderBy(p => p.PayrollNumber).Skip(offset).Take(limit).ToListAsync(ct);
        return new Page<PayslipView>([.. rows.Select(r => ToView(r, run.PayPeriod, withWorkings: false))], total, offset, limit);
    }

    public async Task<PayslipView> PayslipAsync(Guid runId, int employeeId, CancellationToken ct = default)
    {
        var run = await db.Runs.AsNoTracking().SingleOrDefaultAsync(r => r.Id == runId, ct) ?? throw new NotFoundException($"Run {runId}");
        var row = await db.Payslips.AsNoTracking().SingleOrDefaultAsync(p => p.RunId == runId && p.EmployeeId == employeeId, ct)
            ?? throw new NotFoundException($"Payslip for employee {employeeId}");
        return ToView(row, run.PayPeriod, withWorkings: true);
    }

    private static PayslipView ToView(PayslipRow r, PayPeriod period, bool withWorkings) => new(
        r.PayrollNumber, period.ToString(), r.TaxCode, r.NiCategory, r.WorkerCategory, r.Gross, r.SalarySacrifice, r.TaxablePay, r.Tax,
        r.EmployeeNi, r.EmployerNi, r.StudentLoan, r.PostgraduateLoan, r.EmployeePension, r.EmployerPension, r.NetPay,
        r.RegulatoryLimitApplied, withWorkings ? r.Workings.Split('\n') : null);
}
