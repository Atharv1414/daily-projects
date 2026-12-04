using Microsoft.EntityFrameworkCore;
using Screening.Application.Persistence;
using Screening.Domain;

namespace Screening.Application.Pipeline;

/// <summary>
/// In-memory behaviour state: customer profiles, receiving-account activity and the confirmed-mule list.
/// Only the screening worker touches it (all changes arrive through the same channel), so it is not thread-safe
/// on purpose: a single writer keeps every customer's history in submission order without locks.
/// </summary>
public sealed class ProfileStore
{
    private readonly Dictionary<long, CustomerProfile> _customers = [];
    private readonly Dictionary<string, BeneficiaryActivity> _beneficiaries = new(StringComparer.Ordinal);
    private readonly HashSet<string> _mules = new(StringComparer.Ordinal);

    public bool Warm { get; private set; }

    public int CustomerCount => _customers.Count;

    public CustomerProfile? Customer(long id) => _customers.GetValueOrDefault(id);

    public CustomerProfile AddCustomer(long id, bool vulnerable)
    {
        var profile = new CustomerProfile(id, vulnerable);
        _customers[id] = profile;
        return profile;
    }

    public BeneficiaryActivity? Beneficiary(string key) => _beneficiaries.GetValueOrDefault(key);

    public bool IsMule(string key) => _mules.Contains(key);

    public void MarkMule(string key) => _mules.Add(key);

    public void Record(long customerId, PaymentEvent payment, bool released)
    {
        if (!_customers.TryGetValue(customerId, out var profile))
        {
            profile = AddCustomer(customerId, vulnerable: false);
        }

        var newRelationship = profile.Payee(payment.PayeeKey) is not { Trusted: true };
        profile.Record(payment, released);
        if (!_beneficiaries.TryGetValue(payment.PayeeKey, out var activity))
        {
            activity = new BeneficiaryActivity();
            _beneficiaries[payment.PayeeKey] = activity;
        }

        if (newRelationship)
        {
            activity.Record(payment.At, customerId);
        }
    }

    /// <summary>Forget everything, for example after a failed commit left memory ahead of the database.</summary>
    public void Reset()
    {
        _customers.Clear();
        _beneficiaries.Clear();
        _mules.Clear();
        Warm = false;
    }

    /// <summary>Rebuilds state from the database: customers, the mule list, and payments in the look-back window.</summary>
    public async Task WarmAsync(ScreeningDbContext db, DateTimeOffset now, TimeSpan lookBack, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(db);
        Reset();
        await foreach (var c in db.Customers.AsNoTracking().Select(c => new { c.Id, c.Vulnerable }).AsAsyncEnumerable().WithCancellation(ct))
        {
            AddCustomer(c.Id, c.Vulnerable);
        }

        await foreach (var m in db.Directory.AsNoTracking().Where(d => d.ConfirmedMule)
                           .Select(d => new { d.SortCode, d.AccountNumber }).AsAsyncEnumerable().WithCancellation(ct))
        {
            MarkMule(new AccountRef(m.SortCode, m.AccountNumber).Key);
        }

        var since = now - lookBack;
        var history = db.Payments.AsNoTracking().Where(p => p.SubmittedAt >= since).OrderBy(p => p.SubmittedAt)
            .Select(p => new { p.CustomerId, p.SubmittedAt, p.AmountPence, p.PayeeSortCode, p.PayeeAccountNumber, p.Status });
        await foreach (var p in history.AsAsyncEnumerable().WithCancellation(ct))
        {
            var released = p.Status is PaymentStatus.Released or PaymentStatus.ReleasedAfterReview;
            Record(p.CustomerId, new PaymentEvent(p.SubmittedAt, new Money(p.AmountPence), new AccountRef(p.PayeeSortCode, p.PayeeAccountNumber).Key), released);
        }

        Warm = true;
    }
}
