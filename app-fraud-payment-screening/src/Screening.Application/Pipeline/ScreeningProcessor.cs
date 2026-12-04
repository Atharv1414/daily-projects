using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using Screening.Application.Persistence;
using Screening.Domain;

namespace Screening.Application.Pipeline;

public sealed record BatchResult(ScreenWork Work, PaymentOutcome? Outcome, Exception? Error);

/// <summary>
/// Screens a batch of work items against the behaviour store and commits the batch in one transaction. Batching
/// amortises SQLite's per-commit fsync across many payments, which is where most of the throughput comes from.
/// </summary>
public sealed class ScreeningProcessor(ProfileStore store, RiskThresholds thresholds)
{
    internal static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    private sealed record Pending(ScreenWork Work, PaymentRow Row, CaseRow? Case, Assessment Assessment, CopResult Cop);

    public async Task<IReadOnlyList<BatchResult>> ProcessAsync(ScreeningDbContext db, IReadOnlyList<WorkItem> items, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(db);
        ArgumentNullException.ThrowIfNull(items);
        var results = new List<BatchResult>();
        var pending = new List<Pending>();
        var inBatch = new Dictionary<(long, string), Pending>();

        foreach (var item in items)
        {
            switch (item)
            {
                case TrustPayeeWork t:
                    store.Customer(t.CustomerId)?.TrustPayee(t.PayeeKey);
                    break;
                case MarkMuleWork m:
                    store.MarkMule(m.PayeeKey);
                    break;
                case ScreenWork s:
                    try
                    {
                        var key = (s.Request.CustomerId, s.Request.IdempotencyKey);
                        if (inBatch.TryGetValue(key, out var twin))
                        {
                            EnsureSame(s.Request, twin.Row);
                            pending.Add(twin with { Work = s });
                            continue;
                        }

                        var replay = await ReplayAsync(db, s.Request, ct);
                        if (replay is not null)
                        {
                            results.Add(new BatchResult(s, replay, null));
                            continue;
                        }

                        var screened = await ScreenAsync(db, s, ct);
                        inBatch[key] = screened;
                        pending.Add(screened);
                    }
                    catch (AppException e)
                    {
                        results.Add(new BatchResult(s, null, e));
                    }

                    break;
                default:
                    throw new ArgumentException($"Unknown work item {item.GetType().Name}.", nameof(items));
            }
        }

        await db.SaveChangesAsync(ct);
        var firstOfKey = new HashSet<Guid>();
        foreach (var p in pending)
        {
            var replayed = !firstOfKey.Add(p.Row.Id);
            results.Add(new BatchResult(p.Work, ToOutcome(p.Row, p.Case?.Id, p.Assessment.Signals, p.Cop, replayed), null));
        }

        return results;
    }

    private async Task<Pending> ScreenAsync(ScreeningDbContext db, ScreenWork work, CancellationToken ct)
    {
        var request = work.Request;
        var profile = store.Customer(request.CustomerId);
        if (profile is null)
        {
            var customer = await db.Customers.AsNoTracking().FirstOrDefaultAsync(c => c.Id == request.CustomerId, ct)
                ?? throw new NotFoundException($"Customer {request.CustomerId}");
            profile = store.AddCustomer(customer.Id, customer.Vulnerable);
        }

        var holder = await db.Directory.AsNoTracking()
            .FirstOrDefaultAsync(d => d.SortCode == request.Payee.SortCode && d.AccountNumber == request.Payee.AccountNumber, ct);
        var cop = PayeeNameMatcher.Check(request.PayeeName, request.PayeeKind, holder?.HolderName, holder?.Kind ?? AccountKind.Personal);
        var payeeKey = request.Payee.Key;
        var input = new ScreeningInput(
            request.CustomerId, request.Payee, request.Amount, request.Reference, request.Channel, request.NewDevice, work.At,
            cop, store.IsMule(payeeKey) || holder?.ConfirmedMule == true, holder?.Kind ?? AccountKind.Personal);
        var assessment = RiskEngine.Assess(input, profile, store.Beneficiary(payeeKey), thresholds);

        var status = assessment.Decision switch
        {
            Decision.Release => PaymentStatus.Released,
            Decision.Hold => PaymentStatus.Held,
            _ => PaymentStatus.Blocked,
        };
        store.Record(request.CustomerId, new PaymentEvent(work.At, request.Amount, payeeKey), status == PaymentStatus.Released);

        var row = new PaymentRow
        {
            Id = Guid.CreateVersion7(work.At),
            CustomerId = request.CustomerId,
            IdempotencyKey = request.IdempotencyKey,
            PayeeSortCode = request.Payee.SortCode,
            PayeeAccountNumber = request.Payee.AccountNumber,
            PayeeName = request.PayeeName,
            PayeeKind = request.PayeeKind,
            AmountPence = request.Amount.Pence,
            Reference = request.Reference,
            Channel = request.Channel,
            NewDevice = request.NewDevice,
            SubmittedAt = work.At,
            Status = status,
            Score = assessment.Score,
            CopOutcome = cop.Outcome,
            CopSimilarity = cop.Similarity,
            SignalCodes = string.Join(',', assessment.Signals.Select(s => s.Code)),
            SignalsJson = JsonSerializer.Serialize(assessment.Signals, Json),
        };
        db.Payments.Add(row);

        CaseRow? caseRow = null;
        if (status != PaymentStatus.Released)
        {
            var priority = status == PaymentStatus.Blocked || profile.Vulnerable ? CasePriority.High : CasePriority.Normal;
            var review = new ReviewCase { PaymentId = row.Id, Priority = priority, OpenedAt = work.At };
            caseRow = new CaseRow
            {
                PaymentId = row.Id,
                Priority = priority,
                Status = CaseStatus.Open,
                OpenedAt = work.At,
                DueBy = review.DueBy,
            };
            db.Cases.Add(caseRow);
        }

        return new Pending(work, row, caseRow, assessment, cop);
    }

    private static async Task<PaymentOutcome?> ReplayAsync(ScreeningDbContext db, PaymentRequest request, CancellationToken ct)
    {
        var existing = await db.Payments.AsNoTracking()
            .FirstOrDefaultAsync(p => p.CustomerId == request.CustomerId && p.IdempotencyKey == request.IdempotencyKey, ct);
        if (existing is null)
        {
            return null;
        }

        EnsureSame(request, existing);
        var caseId = await db.Cases.AsNoTracking().Where(c => c.PaymentId == existing.Id).Select(c => (long?)c.Id).FirstOrDefaultAsync(ct);
        var signals = JsonSerializer.Deserialize<List<Signal>>(existing.SignalsJson, Json) ?? [];
        var cop = new CopResult(existing.CopOutcome, existing.CopSimilarity, null);
        return ToOutcome(existing, caseId, signals, cop, replayed: true);
    }

    /// <summary>A reused key must describe the same payment; otherwise it is a client bug, not a retry.</summary>
    private static void EnsureSame(PaymentRequest request, PaymentRow row)
    {
        if (row.AmountPence != request.Amount.Pence || row.PayeeSortCode != request.Payee.SortCode
            || row.PayeeAccountNumber != request.Payee.AccountNumber)
        {
            throw new ConflictException($"Idempotency key '{request.IdempotencyKey}' was already used for a different payment.");
        }
    }

    private static PaymentOutcome ToOutcome(PaymentRow row, long? caseId, IReadOnlyList<Signal> signals, CopResult cop, bool replayed) =>
        new(row.Id, row.Status, row.Score, signals, cop.Outcome, cop.NameToShow, caseId, replayed);
}
