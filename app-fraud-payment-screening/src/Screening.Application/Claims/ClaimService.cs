using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using Screening.Application.Persistence;
using Screening.Application.Pipeline;
using Screening.Domain;

namespace Screening.Application.Claims;

public sealed record SubmitClaim(long CustomerId, IReadOnlyList<Guid>? PaymentIds, bool FirstPartyFraud, bool GrossNegligence);

public sealed record ClaimView(
    long Id, long CustomerId, DateTimeOffset ReportedAt, bool Eligible, decimal Claimed, decimal Reimbursed, decimal Excess,
    decimal SendingBankShare, IReadOnlyList<ShareView> ReceivingBankShares, DateOnly DecideBy, IReadOnlyList<string> Notes);

public sealed record ShareView(string Bank, decimal Amount);

/// <summary>Records an APP scam reimbursement claim and works out who pays what under the PSR rules.</summary>
public sealed class ClaimService(ScreeningDbContext db, TimeProvider clock)
{
    public async Task<ClaimView> CreateAsync(SubmitClaim body, string actor, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(body);
        var ids = body.PaymentIds?.Distinct().ToList() ?? [];
        if (ids.Count is 0 or > 100)
        {
            throw ValidationException.For("paymentIds", "List between 1 and 100 payments.");
        }

        var customer = await db.Customers.AsNoTracking().FirstOrDefaultAsync(c => c.Id == body.CustomerId, ct)
            ?? throw new NotFoundException($"Customer {body.CustomerId}");
        var payments = await db.Payments.AsNoTracking().Where(p => ids.Contains(p.Id)).ToListAsync(ct);
        if (payments.Count != ids.Count || payments.Any(p => p.CustomerId != customer.Id))
        {
            throw ValidationException.For("paymentIds", "Every payment must exist and belong to this customer.");
        }

        if (payments.Any(p => p.Status is PaymentStatus.Held or PaymentStatus.Blocked or PaymentStatus.Stopped))
        {
            throw ValidationException.For("paymentIds", "Only payments that left the bank can be claimed; held or stopped money was never lost.");
        }

        var keys = payments.Select(p => p.PayeeSortCode + p.PayeeAccountNumber).ToHashSet(StringComparer.Ordinal);
        var directory = await db.Directory.AsNoTracking().Where(d => keys.Contains(d.SortCode + d.AccountNumber)).ToListAsync(ct);
        var psps = directory.ToDictionary(d => d.SortCode + d.AccountNumber, d => d.Psp, StringComparer.Ordinal);

        var now = clock.GetUtcNow();
        var facts = new ClaimFacts(
            now,
            [.. payments.Select(p => new ClaimedPayment(
                p.Id,
                new Money(p.AmountPence),
                p.SubmittedAt,
                PaymentRail.FasterPayments,
                psps.GetValueOrDefault(p.PayeeSortCode + p.PayeeAccountNumber, "Unknown PSP"),
                p.PayeeSortCode == customer.SortCode && p.PayeeAccountNumber == customer.AccountNumber))],
            customer.Vulnerable,
            body.FirstPartyFraud,
            body.GrossNegligence);
        var decision = ReimbursementCalculator.Decide(facts);

        var row = new ClaimRow
        {
            CustomerId = customer.Id,
            ReportedAt = now,
            PaymentIds = string.Join(',', ids),
            Eligible = decision.Eligible,
            ClaimedPence = decision.Claimed.Pence,
            ReimbursedPence = decision.Reimbursed.Pence,
            ExcessPence = decision.Excess.Pence,
            SendingSharePence = decision.SendingShare.Pence,
            ReceivingSharesJson = JsonSerializer.Serialize(decision.ReceivingShares.Select(s => new ShareView(s.Psp, s.Amount.Pounds)), ScreeningProcessor.Json),
            NotesJson = JsonSerializer.Serialize(decision.Notes, ScreeningProcessor.Json),
            DecideBy = decision.DecideBy,
            CreatedBy = actor,
        };
        db.Claims.Add(row);
        await db.SaveChangesAsync(ct);
        return ToView(row);
    }

    public async Task<ClaimView> GetAsync(long id, CancellationToken ct) =>
        ToView(await db.Claims.AsNoTracking().FirstOrDefaultAsync(c => c.Id == id, ct) ?? throw new NotFoundException($"Claim {id}"));

    private static ClaimView ToView(ClaimRow c) => new(
        c.Id, c.CustomerId, c.ReportedAt, c.Eligible, new Money(c.ClaimedPence).Pounds, new Money(c.ReimbursedPence).Pounds,
        new Money(c.ExcessPence).Pounds, new Money(c.SendingSharePence).Pounds,
        JsonSerializer.Deserialize<List<ShareView>>(c.ReceivingSharesJson, ScreeningProcessor.Json) ?? [],
        c.DecideBy,
        JsonSerializer.Deserialize<List<string>>(c.NotesJson, ScreeningProcessor.Json) ?? []);
}
