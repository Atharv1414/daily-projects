using Microsoft.EntityFrameworkCore;
using Screening.Application.Payments;
using Screening.Application.Persistence;
using Screening.Application.Pipeline;
using Screening.Domain;

namespace Screening.Application.Cases;

public sealed record CaseSummary(
    long Id, int Version, Guid PaymentId, CasePriority Priority, CaseStatus Status, DateTimeOffset OpenedAt, DateTimeOffset DueBy,
    bool Overdue, string? AssignedTo, decimal Amount, int Score, string Signals);

public sealed record CaseNote(DateTimeOffset At, string Actor, string Action, string Detail);

public sealed record CaseDetail(CaseSummary Case, PaymentView Payment, CaseAction? ProposedAction, string? ProposedBy, string? ApprovedBy, IReadOnlyList<CaseNote> History);

public sealed record PagedResult<T>(IReadOnlyList<T> Items, int Page, int PageSize, int Total);

public sealed record CaseFilter(CaseStatus? Status = null, CasePriority? Priority = null, bool OverdueOnly = false, int Page = 1, int PageSize = 25);

/// <summary>
/// Analyst workflow over held payments. Each change loads the case, applies the domain rules in
/// <see cref="ReviewCase"/>, and saves with an optimistic concurrency check so two analysts cannot both act on
/// the same version.
/// </summary>
public sealed class CaseService(ScreeningDbContext db, ScreeningInbox queue, TimeProvider clock)
{
    public async Task<PagedResult<CaseSummary>> ListAsync(CaseFilter filter, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(filter);
        if (filter.Page < 1 || filter.PageSize is < 1 or > 200)
        {
            throw ValidationException.For("page", "Page must be at least 1 and page size between 1 and 200.");
        }

        var now = clock.GetUtcNow();
        var query = from c in db.Cases.AsNoTracking()
                    join p in db.Payments.AsNoTracking() on c.PaymentId equals p.Id
                    select new { c, p };
        if (filter.Status is { } status)
        {
            query = query.Where(x => x.c.Status == status);
        }

        if (filter.Priority is { } priority)
        {
            query = query.Where(x => x.c.Priority == priority);
        }

        if (filter.OverdueOnly)
        {
            query = query.Where(x => x.c.DueBy < now && x.c.Status != CaseStatus.Released && x.c.Status != CaseStatus.ConfirmedFraud);
        }

        var total = await query.CountAsync(ct);

        // Most urgent first: high priority, then earliest due.
        var rows = await query.OrderByDescending(x => x.c.Priority == CasePriority.High).ThenBy(x => x.c.DueBy).ThenBy(x => x.c.Id)
            .Skip((filter.Page - 1) * filter.PageSize).Take(filter.PageSize).ToListAsync(ct);
        return new PagedResult<CaseSummary>([.. rows.Select(x => Summary(x.c, x.p, now))], filter.Page, filter.PageSize, total);
    }

    public async Task<CaseDetail> GetAsync(long id, CancellationToken ct)
    {
        var row = await db.Cases.AsNoTracking().FirstOrDefaultAsync(c => c.Id == id, ct) ?? throw new NotFoundException($"Case {id}");
        var payment = await db.Payments.AsNoTracking().FirstAsync(p => p.Id == row.PaymentId, ct);
        var notes = await db.CaseNotes.AsNoTracking().Where(n => n.CaseId == id).OrderBy(n => n.Id)
            .Select(n => new CaseNote(n.At, n.Actor, n.Action, n.Detail)).ToListAsync(ct);
        return new CaseDetail(Summary(row, payment, clock.GetUtcNow()), PaymentService.ToView(payment), row.ProposedAction, row.ProposedBy, row.ApprovedBy, notes);
    }

    public Task<CaseDetail> AssignAsync(long id, string actor, int version, CancellationToken ct) =>
        ChangeAsync(id, actor, version, "assigned", $"Assigned to {actor}.", (c, _) => c.Assign(actor), ct);

    public Task<CaseDetail> ProposeAsync(long id, string actor, int version, CaseAction action, string? note, CancellationToken ct) =>
        ChangeAsync(id, actor, version, "proposed", $"{action}: {Trim(note)}", (c, _) => c.Propose(actor, action), ct);

    public Task<CaseDetail> RejectAsync(long id, string actor, int version, string? note, CancellationToken ct) =>
        ChangeAsync(id, actor, version, "rejected", $"Proposal sent back: {Trim(note)}", (c, _) => c.Reject(actor), ct);

    public async Task<CaseDetail> ApproveAsync(long id, string actor, int version, CancellationToken ct)
    {
        WorkItem? followUp = null;
        AccountRef? muleAccount = null;
        var detail = await ChangeAsync(id, actor, version, "approved", "Outcome approved.", (c, payment) =>
        {
            c.Approve(actor, clock.GetUtcNow());
            var payee = new AccountRef(payment.PayeeSortCode, payment.PayeeAccountNumber);
            if (c.Status == CaseStatus.Released)
            {
                payment.Status = PaymentStatus.ReleasedAfterReview;
                followUp = new TrustPayeeWork(payment.CustomerId, payee.Key);
            }
            else
            {
                payment.Status = PaymentStatus.Stopped;
                muleAccount = payee;
                followUp = new MarkMuleWork(payee.Key);
            }

            payment.Version++;
        }, ct);

        if (muleAccount is { } mule)
        {
            var account = await db.Directory.FirstOrDefaultAsync(d => d.SortCode == mule.SortCode && d.AccountNumber == mule.AccountNumber, ct);
            if (account is not null && !account.ConfirmedMule)
            {
                account.ConfirmedMule = true;
                account.ConfirmedMuleAt = clock.GetUtcNow();
                await db.SaveChangesAsync(ct);
            }
        }

        // The behaviour store belongs to the screening writer, so tell it through the queue rather than touching it here.
        await queue.PostAsync(followUp!, ct);
        return detail;
    }

    private async Task<CaseDetail> ChangeAsync(
        long id, string actor, int version, string action, string detail, Action<ReviewCase, PaymentRow> change, CancellationToken ct)
    {
        var row = await db.Cases.FirstOrDefaultAsync(c => c.Id == id, ct) ?? throw new NotFoundException($"Case {id}");
        if (row.Version != version)
        {
            throw new ConflictException($"Case {id} is at version {row.Version}, not {version}; reload it.");
        }

        var payment = await db.Payments.FirstAsync(p => p.Id == row.PaymentId, ct);
        var review = ReviewCase.Restore(row.PaymentId, row.Priority, row.OpenedAt, row.Status, row.AssignedTo,
            row.ProposedAction, row.ProposedBy, row.ApprovedBy, row.ClosedAt);
        try
        {
            change(review, payment);
        }
        catch (CaseRuleException e)
        {
            throw e.Message.StartsWith("Four-eyes", StringComparison.Ordinal)
                ? new ControlViolationException(e.Message)
                : new ConflictException(e.Message);
        }

        row.Status = review.Status;
        row.AssignedTo = review.AssignedTo;
        row.ProposedAction = review.ProposedAction;
        row.ProposedBy = review.ProposedBy;
        row.ApprovedBy = review.ApprovedBy;
        row.ClosedAt = review.ClosedAt;
        row.Version++;
        db.CaseNotes.Add(new CaseNoteRow { CaseId = id, At = clock.GetUtcNow(), Actor = actor, Action = action, Detail = detail });
        try
        {
            await db.SaveChangesAsync(ct);
        }
        catch (DbUpdateConcurrencyException)
        {
            throw new ConflictException($"Case {id} was changed by someone else; reload it.");
        }

        return await GetAsync(id, ct);
    }

    private static CaseSummary Summary(CaseRow c, PaymentRow p, DateTimeOffset now) => new(
        c.Id, c.Version, c.PaymentId, c.Priority, c.Status, c.OpenedAt, c.DueBy,
        c.Status is not (CaseStatus.Released or CaseStatus.ConfirmedFraud) && now > c.DueBy,
        c.AssignedTo, new Money(p.AmountPence).Pounds, p.Score, p.SignalCodes);

    private static string Trim(string? note) => string.IsNullOrWhiteSpace(note) ? "(no note)" : note.Trim()[..Math.Min(note.Trim().Length, 400)];
}
