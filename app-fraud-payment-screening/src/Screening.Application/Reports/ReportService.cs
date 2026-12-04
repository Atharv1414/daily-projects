using Microsoft.EntityFrameworkCore;
using Screening.Application.Persistence;
using Screening.Application.Pipeline;
using Screening.Domain;

namespace Screening.Application.Reports;

public sealed record StatusLine(PaymentStatus Status, int Payments, decimal Value);

public sealed record SignalLine(string Code, int Payments, double ShareOfHeld);

public sealed record CaseBacklog(int Open, int Assigned, int AwaitingApproval, int Overdue, double? MedianMinutesToClose);

public sealed record Summary(
    DateTimeOffset From, DateTimeOffset To, int Payments, double InterventionRate, IReadOnlyList<StatusLine> ByStatus,
    IReadOnlyList<SignalLine> TopSignals, CaseBacklog Cases, int QueueDepth);

/// <summary>Operational view for the fraud team lead: how much is being stopped, why, and whether the queue keeps up.</summary>
public sealed class ReportService(ScreeningDbContext db, ScreeningInbox queue, TimeProvider clock)
{
    public async Task<Summary> SummaryAsync(DateTimeOffset? from, DateTimeOffset? to, CancellationToken ct)
    {
        var end = to ?? clock.GetUtcNow();
        var start = from ?? end.AddDays(-7);
        if (start >= end)
        {
            throw ValidationException.For("from", "'from' must be before 'to'.");
        }

        var window = db.Payments.AsNoTracking().Where(p => p.SubmittedAt >= start && p.SubmittedAt <= end);
        var byStatus = await window.GroupBy(p => p.Status)
            .Select(g => new { Status = g.Key, Count = g.Count(), Pence = g.Sum(p => p.AmountPence) })
            .ToListAsync(ct);
        var total = byStatus.Sum(s => s.Count);
        var intervened = byStatus.Where(s => s.Status != PaymentStatus.Released).Sum(s => s.Count);

        var heldCodes = await window.Where(p => p.Status != PaymentStatus.Released).Select(p => p.SignalCodes).ToListAsync(ct);
        var signals = heldCodes.SelectMany(c => c.Split(',', StringSplitOptions.RemoveEmptyEntries))
            .GroupBy(c => c, StringComparer.Ordinal)
            .Select(g => new SignalLine(g.Key, g.Count(), heldCodes.Count == 0 ? 0 : Math.Round((double)g.Count() / heldCodes.Count, 3)))
            .OrderByDescending(s => s.Payments).ThenBy(s => s.Code, StringComparer.Ordinal).Take(8).ToList();

        var now = clock.GetUtcNow();
        var cases = await db.Cases.AsNoTracking().Where(c => c.OpenedAt >= start && c.OpenedAt <= end)
            .Select(c => new { c.Status, c.OpenedAt, c.ClosedAt, c.DueBy }).ToListAsync(ct);
        var closeMinutes = cases.Where(c => c.ClosedAt is not null).Select(c => (c.ClosedAt!.Value - c.OpenedAt).TotalMinutes).Order().ToList();
        var backlog = new CaseBacklog(
            cases.Count(c => c.Status == CaseStatus.Open),
            cases.Count(c => c.Status == CaseStatus.Assigned),
            cases.Count(c => c.Status == CaseStatus.AwaitingApproval),
            cases.Count(c => c.Status is not (CaseStatus.Released or CaseStatus.ConfirmedFraud) && now > c.DueBy),
            closeMinutes.Count == 0 ? null : Math.Round(closeMinutes[closeMinutes.Count / 2], 1));

        return new Summary(
            start, end, total, total == 0 ? 0 : Math.Round((double)intervened / total, 4),
            [.. byStatus.OrderBy(s => s.Status).Select(s => new StatusLine(s.Status, s.Count, new Money(s.Pence).Pounds))],
            signals, backlog, queue.Depth);
    }
}
