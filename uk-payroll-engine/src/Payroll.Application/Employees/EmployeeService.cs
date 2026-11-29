using System.Text.RegularExpressions;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Logging;
using Payroll.Application.Persistence;
using Payroll.Domain;

namespace Payroll.Application.Employees;

public sealed record NewEmployee(
    string PayrollNumber,
    string FullName,
    DateOnly DateOfBirth,
    string NiNumber,
    PayFrequency Frequency,
    decimal AnnualSalary,
    decimal WeeklyHours,
    DateOnly StartDate,
    string? TaxCode = null,
    StarterStatement? Starter = null,
    TaxRegime Regime = TaxRegime.RestOfUk,
    NiCategory? NiCategory = null,
    bool IsDirector = false,
    bool IsApprentice = false,
    IReadOnlyList<StudentLoanType>? StudentLoans = null,
    int? PensionSchemeId = null,
    decimal PreviousTaxablePay = 0m,
    decimal PreviousTax = 0m);

public sealed record EmployeeChange(
    int ExpectedVersion,
    string? TaxCode = null,
    NiCategory? NiCategory = null,
    decimal? AnnualSalary = null,
    bool? PensionOptedOut = null,
    bool? PensionOptedIn = null,
    DateOnly? LeaveDate = null,
    IReadOnlyList<StudentLoanType>? StudentLoans = null);

public sealed record EmployeeView(
    int Id,
    string PayrollNumber,
    string FullName,
    string NiNumberMasked,
    string TaxCode,
    NiCategory NiCategory,
    PayFrequency Frequency,
    decimal AnnualSalary,
    string? PensionScheme,
    bool PensionOptedOut,
    IReadOnlyCollection<StudentLoanType> StudentLoans,
    DateOnly StartDate,
    DateOnly? LeaveDate,
    int Version);

public sealed record Page<T>(IReadOnlyList<T> Items, int Total, int Offset, int Limit);

public sealed partial class EmployeeService(PayrollDbContext db, TimeProvider clock, ILogger<EmployeeService> logger)
{
    public async Task<EmployeeView> CreateAsync(NewEmployee request, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(request);
        var errors = new Dictionary<string, string[]>();
        void Fail(string field, string message) => errors[field] = [message];

        if (!PayrollNumberShape().IsMatch(request.PayrollNumber ?? ""))
        {
            Fail(nameof(request.PayrollNumber), "Use 3 to 16 letters, digits or dashes.");
        }

        if (string.IsNullOrWhiteSpace(request.FullName) || request.FullName.Length > 120)
        {
            Fail(nameof(request.FullName), "A name of up to 120 characters is required.");
        }

        var ni = NormaliseNi(request.NiNumber);
        if (ni is null)
        {
            Fail(nameof(request.NiNumber), "Not a valid National Insurance number (for example QQ123456C).");
        }

        if (request.AnnualSalary is < 0m or > 10_000_000m)
        {
            Fail(nameof(request.AnnualSalary), "Salary must be between £0 and £10m.");
        }

        if (request.WeeklyHours is < 0m or > 100m)
        {
            Fail(nameof(request.WeeklyHours), "Weekly hours must be between 0 and 100.");
        }

        var today = DateOnly.FromDateTime(clock.GetUtcNow().UtcDateTime);
        var age = MinimumWage.AgeOn(request.DateOfBirth, request.StartDate);
        if (age is < 13 or > 100)
        {
            Fail(nameof(request.DateOfBirth), $"An age of {age} at the start date is not plausible.");
        }

        // A P45 code wins; otherwise the starter checklist decides; with neither we must use the emergency code.
        TaxCode? code = null;
        if (request.TaxCode is not null)
        {
            if (!Domain.TaxCode.TryParse(request.TaxCode, out code))
            {
                Fail(nameof(request.TaxCode), $"'{request.TaxCode}' is not a valid tax code.");
            }
        }
        else
        {
            code = request.Starter is { } statement ? Starters.CodeFor(statement, request.Regime) : Domain.TaxCode.Emergency(request.Regime);
        }

        if (request.PensionSchemeId is { } schemeId && !await db.PensionSchemes.AnyAsync(s => s.Id == schemeId, ct))
        {
            Fail(nameof(request.PensionSchemeId), $"Pension scheme {schemeId} does not exist.");
        }

        if (errors.Count > 0)
        {
            throw new ValidationException(errors);
        }

        if (await db.Employees.AnyAsync(e => e.PayrollNumber == request.PayrollNumber || e.NiNumber == ni, ct))
        {
            throw new ConflictException("An employee with that payroll number or NI number already exists.");
        }

        var rules = RuleBook.For(RuleBook.Supported.Max());
        var row = new EmployeeRow
        {
            PayrollNumber = request.PayrollNumber!,
            FullName = request.FullName.Trim(),
            DateOfBirth = request.DateOfBirth,
            NiNumber = ni!,
            TaxCode = code!.Text,
            NiCategory = request.NiCategory ?? NiCalculator.Suggest(age, request.IsApprentice, rules.StatePensionAge),
            IsDirector = request.IsDirector,
            IsApprentice = request.IsApprentice,
            Frequency = request.Frequency,
            AnnualSalary = request.AnnualSalary,
            WeeklyHours = request.WeeklyHours,
            StudentLoans = string.Join(',', (request.StudentLoans ?? []).Distinct()),
            PensionSchemeId = request.PensionSchemeId,
            StartDate = request.StartDate,
            PreviousTaxablePay = request.PreviousTaxablePay,
            PreviousTax = request.PreviousTax,
            PreviousEmploymentTaxYear = TaxYear.Containing(request.StartDate).StartYear,
        };
        db.Employees.Add(row);
        await db.SaveChangesAsync(ct);
        LogCreated(logger, row.PayrollNumber, row.TaxCode, today);
        return await GetAsync(row.Id, ct);
    }

    public async Task<EmployeeView> UpdateAsync(int id, EmployeeChange change, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(change);
        var row = await db.Employees.SingleOrDefaultAsync(e => e.Id == id, ct) ?? throw new NotFoundException($"Employee {id}");
        if (row.Version != change.ExpectedVersion)
        {
            throw new ConflictException($"Employee {id} is at version {row.Version}, not {change.ExpectedVersion}. Reload and retry.");
        }

        if (change.TaxCode is not null)
        {
            row.TaxCode = Domain.TaxCode.TryParse(change.TaxCode, out var code)
                ? code!.Text
                : throw ValidationException.For(nameof(change.TaxCode), $"'{change.TaxCode}' is not a valid tax code.");
        }

        if (change.LeaveDate is { } leave && leave < row.StartDate)
        {
            throw ValidationException.For(nameof(change.LeaveDate), "Leave date is before the start date.");
        }

        if (change.PensionOptedOut == true && change.PensionOptedIn == true)
        {
            throw ValidationException.For(nameof(change.PensionOptedIn), "Cannot opt in and out at once.");
        }

        row.NiCategory = change.NiCategory ?? row.NiCategory;
        row.AnnualSalary = change.AnnualSalary ?? row.AnnualSalary;
        row.PensionOptedOut = change.PensionOptedOut ?? row.PensionOptedOut;
        row.PensionOptedIn = change.PensionOptedIn ?? row.PensionOptedIn;
        row.LeaveDate = change.LeaveDate ?? row.LeaveDate;
        if (change.StudentLoans is not null)
        {
            row.StudentLoans = string.Join(',', change.StudentLoans.Distinct());
        }

        row.Version++;
        try
        {
            await db.SaveChangesAsync(ct);
        }
        catch (DbUpdateConcurrencyException)
        {
            throw new ConflictException($"Employee {id} was changed by someone else. Reload and retry.");
        }

        return await GetAsync(id, ct);
    }

    public async Task<EmployeeView> GetAsync(int id, CancellationToken ct = default)
    {
        var row = await db.Employees.AsNoTracking().Include(e => e.PensionScheme).SingleOrDefaultAsync(e => e.Id == id, ct)
            ?? throw new NotFoundException($"Employee {id}");
        return ToView(row);
    }

    public async Task<Page<EmployeeView>> ListAsync(
        PayFrequency? frequency, string? search, int offset, int limit, CancellationToken ct = default)
    {
        limit = Math.Clamp(limit, 1, 200);
        offset = Math.Max(0, offset);
        var query = db.Employees.AsNoTracking().Include(e => e.PensionScheme).AsQueryable();
        if (frequency is { } f)
        {
            query = query.Where(e => e.Frequency == f);
        }

        if (!string.IsNullOrWhiteSpace(search))
        {
            var term = $"%{search.Trim()}%";
            query = query.Where(e => EF.Functions.Like(e.FullName, term) || EF.Functions.Like(e.PayrollNumber, term));
        }

        var total = await query.CountAsync(ct);
        var rows = await query.OrderBy(e => e.PayrollNumber).Skip(offset).Take(limit).ToListAsync(ct);
        return new Page<EmployeeView>([.. rows.Select(ToView)], total, offset, limit);
    }

    /// <summary>
    /// Uppercases and strips spaces, then checks HMRC's format: two prefix letters (not D, F, I, Q, U or V; second
    /// not O; not the reserved pairs), six digits and a suffix A to D. QQ, HMRC's never-issued example prefix,
    /// is accepted so test and demo data never needs a number that could be real.
    /// </summary>
    public static string? NormaliseNi(string? value)
    {
        var ni = (value ?? "").Replace(" ", "", StringComparison.Ordinal).ToUpperInvariant();
        if (!NiShape().IsMatch(ni) && !TestNiShape().IsMatch(ni))
        {
            return null;
        }

        string[] reserved = ["BG", "GB", "KN", "NK", "NT", "TN", "ZZ"];
        return reserved.Contains(ni[..2], StringComparer.Ordinal) ? null : ni;
    }

    private static EmployeeView ToView(EmployeeRow e) => new(
        e.Id, e.PayrollNumber, e.FullName, $"{e.NiNumber[..2]}****{e.NiNumber[^3..]}", e.TaxCode, e.NiCategory, e.Frequency,
        e.AnnualSalary, e.PensionScheme?.Name, e.PensionOptedOut, e.LoanPlans(), e.StartDate, e.LeaveDate, e.Version);

    [GeneratedRegex("^[A-Za-z0-9-]{3,16}$")]
    private static partial Regex PayrollNumberShape();

    [GeneratedRegex("^[A-CEGHJ-PR-TW-Z][A-CEGHJ-NPR-TW-Z][0-9]{6}[A-D]$")]
    private static partial Regex NiShape();

    [GeneratedRegex("^QQ[0-9]{6}[A-D]$")]
    private static partial Regex TestNiShape();

    [LoggerMessage(Level = LogLevel.Information, Message = "Employee {PayrollNumber} created with tax code {TaxCode} on {Today}")]
    private static partial void LogCreated(ILogger logger, string payrollNumber, string taxCode, DateOnly today);
}
