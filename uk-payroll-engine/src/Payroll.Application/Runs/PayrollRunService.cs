using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using Payroll.Application.Persistence;
using Payroll.Domain;

namespace Payroll.Application.Runs;

public sealed record CreateRun(int TaxYear, PayFrequency Frequency, int Period, DateOnly PayDate, string IdempotencyKey);

public sealed record RunView(
    Guid Id,
    string Period,
    int TaxYear,
    PayFrequency Frequency,
    int PeriodNumber,
    DateOnly PayDate,
    RunStatus Status,
    string CreatedBy,
    string? CalculatedBy,
    string? ApprovedBy,
    int Version);

public sealed record RunTotals(
    int Payslips,
    decimal Gross,
    decimal Tax,
    decimal EmployeeNi,
    decimal EmployerNi,
    decimal StudentLoans,
    decimal EmployeePension,
    decimal EmployerPension,
    decimal NetPay,
    int RegulatoryLimitHits);

public sealed record CreateRunResult(RunView Run, bool Created);

public sealed record NewAdjustment(int EmployeeId, PayElementKind Kind, string Description, decimal Amount);

public sealed class PayrollOptions
{
    public const string Section = "Payroll";

    /// <summary>Refuse to calculate period n until period n-1 is finalised, so year-to-date figures are complete.</summary>
    public bool RequireSequentialPeriods { get; set; } = true;
}

/// <summary>
/// The payroll run lifecycle: Draft → Calculated → Approved → Finalised. Calculation can be repeated freely until
/// approval; approval needs a second person; finalising is the only step that moves year-to-date totals, and it is
/// safe to retry.
/// </summary>
public sealed partial class PayrollRunService(
    PayrollDbContext db, TimeProvider clock, IOptions<PayrollOptions> options, ILogger<PayrollRunService> logger)
{
    public async Task<CreateRunResult> CreateAsync(CreateRun request, string actor, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(request);
        if (string.IsNullOrWhiteSpace(request.IdempotencyKey) || request.IdempotencyKey.Length > 64)
        {
            throw ValidationException.For("Idempotency-Key", "Send an Idempotency-Key header of 1 to 64 characters.");
        }

        var period = Validate(request);
        var existing = await db.Runs.AsNoTracking().SingleOrDefaultAsync(r => r.IdempotencyKey == request.IdempotencyKey, ct);
        if (existing is not null)
        {
            return SameRequest(existing, request)
                ? new CreateRunResult(ToView(existing), false)
                : throw new ConflictException("That Idempotency-Key was already used for a different run.");
        }

        var row = new PayrollRunRow
        {
            Id = Guid.CreateVersion7(clock.GetUtcNow()),
            TaxYear = period.Year.StartYear,
            Frequency = period.Frequency,
            Period = period.Number,
            PayDate = request.PayDate,
            Status = RunStatus.Draft,
            IdempotencyKey = request.IdempotencyKey,
            CreatedBy = actor,
            CreatedAt = clock.GetUtcNow(),
        };
        db.Runs.Add(row);
        Audit(row.Id, "created", actor, period.ToString());
        try
        {
            await db.SaveChangesAsync(ct);
        }
        catch (DbUpdateException)
        {
            // Two requests raced: either the same key (return the winner) or the same period (a real clash).
            db.ChangeTracker.Clear();
            var winner = await db.Runs.AsNoTracking().SingleOrDefaultAsync(r => r.IdempotencyKey == request.IdempotencyKey, ct);
            if (winner is not null && SameRequest(winner, request))
            {
                return new CreateRunResult(ToView(winner), false);
            }

            throw new ConflictException($"A run for {period} already exists.");
        }

        return new CreateRunResult(ToView(row), true);
    }

    public async Task<RunView> AddAdjustmentAsync(Guid runId, NewAdjustment adjustment, string actor, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(adjustment);
        var run = await LoadAsync(runId, ct);
        Require(run, RunStatus.Draft, RunStatus.Calculated);
        if (!await db.Employees.AnyAsync(e => e.Id == adjustment.EmployeeId, ct))
        {
            throw ValidationException.For(nameof(adjustment.EmployeeId), $"Employee {adjustment.EmployeeId} does not exist.");
        }

        if (adjustment.Amount == 0m || Math.Abs(adjustment.Amount) > 1_000_000m)
        {
            throw ValidationException.For(nameof(adjustment.Amount), "Amount must be non-zero and at most £1m.");
        }

        if ((adjustment.Kind == PayElementKind.Deduction) != (adjustment.Amount < 0m))
        {
            throw ValidationException.For(nameof(adjustment.Amount), "Deductions must be negative and other elements positive.");
        }

        db.Adjustments.Add(new PayAdjustmentRow
        {
            RunId = runId,
            EmployeeId = adjustment.EmployeeId,
            Kind = adjustment.Kind,
            Description = adjustment.Description.Trim(),
            Amount = adjustment.Amount,
        });

        // Anything calculated before this adjustment is now out of date.
        run.Status = RunStatus.Draft;
        run.CalculatedBy = null;
        run.Version++;
        Audit(runId, "adjusted", actor, $"{adjustment.Kind} £{adjustment.Amount:N2} for employee {adjustment.EmployeeId}");
        await SaveAsync(ct);
        return ToView(run);
    }

    public async Task<RunTotals> CalculateAsync(Guid runId, string actor, CancellationToken ct = default)
    {
        var run = await LoadAsync(runId, ct);
        Require(run, RunStatus.Draft, RunStatus.Calculated);
        var period = run.PayPeriod;
        var rules = RuleBook.For(period.Year);

        if (options.Value.RequireSequentialPeriods && period.Number > 1)
        {
            var previousDone = await db.Runs.AnyAsync(
                r => r.TaxYear == run.TaxYear && r.Frequency == run.Frequency && r.Period == period.Number - 1 && r.Status == RunStatus.Finalised, ct);
            if (!previousDone)
            {
                throw new ConflictException($"Finalise {period with { Number = period.Number - 1 }} before calculating {period}.");
            }
        }

        var started = clock.GetTimestamp();
        var adjustments = (await db.Adjustments.AsNoTracking().Where(a => a.RunId == runId).ToListAsync(ct)).ToLookup(a => a.EmployeeId);
        var adjustedIds = adjustments.Select(g => g.Key).ToList();
        var employees = await db.Employees.AsNoTracking().Include(e => e.PensionScheme)
            .Where(e => e.Frequency == run.Frequency && e.StartDate <= period.EndDate
                && (e.LeaveDate == null || e.LeaveDate >= period.StartDate || adjustedIds.Contains(e.Id)))
            .ToListAsync(ct);
        var ytd = await db.YearToDate.AsNoTracking().Where(y => y.TaxYear == run.TaxYear).ToDictionaryAsync(y => y.EmployeeId, ct);

        // The arithmetic is pure, so it can fan out across cores; only the save below touches the database.
        var slips = employees.AsParallel().WithCancellation(ct)
            .Select(e => (e.Id, Slip: PayslipCalculator.Calculate(
                InputFor(e, period, run.PayDate, adjustments[e.Id], ytd.GetValueOrDefault(e.Id)?.ToDomain(), rules), rules)))
            .ToList();

        await using var tx = await db.Database.BeginTransactionAsync(ct);
        await db.Payslips.Where(p => p.RunId == runId).ExecuteDeleteAsync(ct);
        db.Payslips.AddRange(slips.Select(s => PayslipRow.From(runId, s.Id, s.Slip)));
        run.Status = RunStatus.Calculated;
        run.CalculatedBy = actor;
        run.ApprovedBy = null;
        run.Version++;
        Audit(runId, "calculated", actor, $"{slips.Count} payslips");
        await SaveAsync(ct);
        await tx.CommitAsync(ct);

        var label = period.ToString();
        var elapsed = clock.GetElapsedTime(started).TotalMilliseconds;
        LogCalculated(logger, label, slips.Count, elapsed);
        return Totals(slips.Select(s => s.Slip));
    }

    public async Task<RunView> ApproveAsync(Guid runId, string actor, CancellationToken ct = default)
    {
        var run = await LoadAsync(runId, ct);
        Require(run, RunStatus.Calculated);
        if (string.Equals(run.CalculatedBy, actor, StringComparison.OrdinalIgnoreCase))
        {
            throw new ControlViolationException("The person who calculated a run cannot also approve it.");
        }

        run.Status = RunStatus.Approved;
        run.ApprovedBy = actor;
        run.Version++;
        Audit(runId, "approved", actor, null);
        await SaveAsync(ct);
        return ToView(run);
    }

    /// <summary>Moves year-to-date totals on. Retrying a finalised run is a no-op, never a double count.</summary>
    public async Task<RunView> FinaliseAsync(Guid runId, string actor, CancellationToken ct = default)
    {
        var run = await LoadAsync(runId, ct);
        if (run.Status == RunStatus.Finalised)
        {
            return ToView(run);
        }

        Require(run, RunStatus.Approved);
        await using var tx = await db.Database.BeginTransactionAsync(ct);
        var slips = await db.Payslips.AsNoTracking().Where(p => p.RunId == runId).ToListAsync(ct);
        var ids = slips.Select(s => s.EmployeeId).ToList();
        var ytd = await db.YearToDate.Where(y => y.TaxYear == run.TaxYear && ids.Contains(y.EmployeeId)).ToDictionaryAsync(y => y.EmployeeId, ct);

        foreach (var slip in slips)
        {
            if (!ytd.TryGetValue(slip.EmployeeId, out var row))
            {
                row = new YearToDateRow { EmployeeId = slip.EmployeeId, TaxYear = run.TaxYear };
                db.YearToDate.Add(row);
            }
            else if (row.LastPeriod >= run.Period)
            {
                throw new ConflictException($"Employee {slip.PayrollNumber} already has period {row.LastPeriod} in their year to date.");
            }

            var current = row.ToDomain();
            row.Set(
                current with
                {
                    Gross = current.Gross + slip.Gross,
                    TaxablePay = current.TaxablePay + slip.TaxablePay,
                    Tax = current.Tax + slip.Tax,
                    NiableEarnings = current.NiableEarnings + slip.NiableEarnings,
                    EmployeeNi = current.EmployeeNi + slip.EmployeeNi,
                    EmployerNi = current.EmployerNi + slip.EmployerNi,
                    StudentLoan = current.StudentLoan + slip.StudentLoan,
                    PostgraduateLoan = current.PostgraduateLoan + slip.PostgraduateLoan,
                    EmployeePension = current.EmployeePension + slip.EmployeePension,
                    EmployerPension = current.EmployerPension + slip.EmployerPension,
                },
                run.Period);
        }

        run.Status = RunStatus.Finalised;
        run.FinalisedAt = clock.GetUtcNow();
        run.Version++;
        Audit(runId, "finalised", actor, $"{slips.Count} payslips");
        await SaveAsync(ct);
        await tx.CommitAsync(ct);
        return ToView(run);
    }

    public async Task<RunView> GetAsync(Guid runId, CancellationToken ct = default) => ToView(await LoadAsync(runId, ct, track: false));

    public async Task<RunTotals> TotalsAsync(Guid runId, CancellationToken ct = default)
    {
        _ = await LoadAsync(runId, ct, track: false);
        var rows = await db.Payslips.AsNoTracking().Where(p => p.RunId == runId).ToListAsync(ct);
        return new RunTotals(
            rows.Count, rows.Sum(r => r.Gross), rows.Sum(r => r.Tax), rows.Sum(r => r.EmployeeNi), rows.Sum(r => r.EmployerNi),
            rows.Sum(r => r.StudentLoan + r.PostgraduateLoan), rows.Sum(r => r.EmployeePension), rows.Sum(r => r.EmployerPension),
            rows.Sum(r => r.NetPay), rows.Count(r => r.RegulatoryLimitApplied));
    }

    public async Task<IReadOnlyList<AuditRow>> AuditAsync(Guid runId, CancellationToken ct = default) =>
        await db.Audit.AsNoTracking().Where(a => a.RunId == runId).OrderBy(a => a.Id).ToListAsync(ct);

    /// <summary>Builds the calculator input: pro-rated salary, adjustments, YTD and the leaver rule.</summary>
    internal static PayslipInput InputFor(
        EmployeeRow e, PayPeriod period, DateOnly payDate, IEnumerable<PayAdjustmentRow> adjustments, YearToDate? ytd, TaxYearRules rules)
    {
        var periods = PayPeriods.PeriodsPerYear(period.Frequency);
        var from = e.StartDate > period.StartDate ? e.StartDate : period.StartDate;
        var to = e.LeaveDate is { } leave && leave < period.EndDate ? leave : period.EndDate;
        var periodDays = period.EndDate.DayNumber - period.StartDate.DayNumber + 1;
        var workedDays = Math.Max(0, to.DayNumber - from.DayNumber + 1);
        var fullSalary = Money.RoundPence(e.AnnualSalary / periods);
        var salary = workedDays == periodDays ? fullSalary : Money.RoundPence(fullSalary * workedDays / periodDays);

        var elements = new List<PayElement>();
        if (salary > 0m)
        {
            elements.Add(new PayElement(PayElementKind.Salary, workedDays == periodDays ? "Salary" : $"Salary ({workedDays}/{periodDays} days)", salary));
        }

        elements.AddRange(adjustments.Select(a => new PayElement(a.Kind, a.Description, a.Amount)));

        // Paid after leaving (P45 already issued): HMRC says use 0T on a non-cumulative basis.
        var leftBeforePeriod = e.LeaveDate is { } left && left < period.StartDate;
        var code = leftBeforePeriod ? TaxCode.Parse(PrefixFor(TaxCode.Parse(e.TaxCode).Regime) + "0T M1") : TaxCode.Parse(e.TaxCode);
        var age = MinimumWage.AgeOn(e.DateOfBirth, payDate);
        var membership = e.PensionScheme is null || leftBeforePeriod
            ? null
            : new PensionMembership(e.PensionScheme.ToDomain(), e.PensionOptedOut, e.PensionOptedIn);
        var floor = MinimumWage.FloorForPeriod(e.WeeklyHours, age, e.IsApprentice, period.Frequency) * workedDays / periodDays;

        return new PayslipInput
        {
            EmployeeRef = e.PayrollNumber,
            Period = period,
            TaxCode = code,
            NiCategory = e.NiCategory,
            Age = age,
            IsDirector = e.IsDirector,
            Elements = elements,
            YearToDate = ytd ?? YearToDate.Zero,
            Previous = e.PreviousEmploymentTaxYear == period.Year.StartYear && e.PreviousTaxablePay > 0m
                ? new PreviousEmployment(e.PreviousTaxablePay, e.PreviousTax)
                : null,
            StudentLoans = e.LoanPlans(),
            Pension = membership,
            MinimumWageFloor = Money.RoundPence(floor),
        };
    }

    private static string PrefixFor(TaxRegime regime) => regime switch { TaxRegime.Scotland => "S", TaxRegime.Wales => "C", _ => "" };

    private static RunTotals Totals(IEnumerable<Payslip> slips)
    {
        var list = slips.ToList();
        return new RunTotals(
            list.Count, list.Sum(s => s.Gross), list.Sum(s => s.Tax), list.Sum(s => s.EmployeeNi), list.Sum(s => s.EmployerNi),
            list.Sum(s => s.StudentLoan + s.PostgraduateLoan), list.Sum(s => s.EmployeePension), list.Sum(s => s.EmployerPension),
            list.Sum(s => s.NetPay), list.Count(s => s.RegulatoryLimitApplied));
    }

    private static PayPeriod Validate(CreateRun request)
    {
        var year = new TaxYear(request.TaxYear);
        if (!RuleBook.Supported.Contains(year))
        {
            throw ValidationException.For(nameof(request.TaxYear), $"Tax year {year} is not configured.");
        }

        PayPeriod period;
        try
        {
            period = PayPeriods.Create(year, request.Frequency, request.Period);
        }
        catch (PayrollException ex)
        {
            throw ValidationException.For(nameof(request.Period), ex.Message);
        }

        if (request.PayDate < period.StartDate || request.PayDate > period.EndDate)
        {
            throw ValidationException.For(nameof(request.PayDate), $"Pay date must fall in {period} ({period.StartDate:yyyy-MM-dd} to {period.EndDate:yyyy-MM-dd}).");
        }

        return period;
    }

    private static bool SameRequest(PayrollRunRow row, CreateRun request) =>
        row.TaxYear == request.TaxYear && row.Frequency == request.Frequency && row.Period == request.Period && row.PayDate == request.PayDate;

    private static void Require(PayrollRunRow run, params RunStatus[] allowed)
    {
        if (!allowed.Contains(run.Status))
        {
            throw new ConflictException($"Run is {run.Status}; this needs {string.Join(" or ", allowed)}.");
        }
    }

    private async Task<PayrollRunRow> LoadAsync(Guid runId, CancellationToken ct, bool track = true)
    {
        var query = track ? db.Runs : db.Runs.AsNoTracking();
        return await query.SingleOrDefaultAsync(r => r.Id == runId, ct) ?? throw new NotFoundException($"Run {runId}");
    }

    private async Task SaveAsync(CancellationToken ct)
    {
        try
        {
            await db.SaveChangesAsync(ct);
        }
        catch (DbUpdateConcurrencyException)
        {
            throw new ConflictException("The run was changed by another request. Reload and retry.");
        }
    }

    private void Audit(Guid runId, string action, string actor, string? detail) =>
        db.Audit.Add(new AuditRow { RunId = runId, Action = action, Actor = actor, At = clock.GetUtcNow(), Detail = detail });

    private static RunView ToView(PayrollRunRow r) => new(
        r.Id, r.PayPeriod.ToString(), r.TaxYear, r.Frequency, r.Period, r.PayDate, r.Status, r.CreatedBy, r.CalculatedBy, r.ApprovedBy, r.Version);

    [LoggerMessage(Level = LogLevel.Information, Message = "Calculated {Period}: {Count} payslips in {Milliseconds:F0} ms")]
    private static partial void LogCalculated(ILogger logger, string period, int count, double milliseconds);
}
