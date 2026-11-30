using System.Text.Json.Serialization;

namespace PolicyStore.Domain;

public enum PolicyStatus
{
    None,
    Quoted,
    Declined,
    Live,
    Cancelled,
}

public enum ClaimStatus
{
    Open,
    Settled,
    Withdrawn,
}

public sealed record ClaimRecord(string ClaimId, int Term, DateOnly LossDate, Peril Peril, Money Reserve, ClaimStatus Status, Money Paid);

/// <summary>The cover that applied over a run of days (both ends inclusive).</summary>
public sealed record CoverSegment(int Term, DateOnly From, DateOnly To, Cover Cover, RiskAddress Risk, Money AnnualGross);

/// <summary>
/// The current state of a policy, rebuilt by folding its events. Immutable: <see cref="Evolve"/> returns a
/// new state, which makes snapshots and "as it was known at" queries simple and safe to share.
/// </summary>
public sealed record PolicyState
{
    public static PolicyState Empty { get; } = new();

    public PolicyStatus Status { get; init; }

    public string? QuoteReference { get; init; }

    public string? PolicyNumber { get; init; }

    public PolicyHolder? Holder { get; init; }

    public RiskAddress? Risk { get; init; }

    public Cover? Cover { get; init; }

    public int NoClaimsYears { get; init; }

    public PremiumBreakdown? AnnualPremium { get; init; }

    public string? RateVersion { get; init; }

    public DateTimeOffset? QuoteValidUntil { get; init; }

    public DateTimeOffset? BoundAt { get; init; }

    public int Term { get; init; }

    public DateOnly? Inception { get; init; }

    public DateOnly? Expiry { get; init; }

    public DateOnly? LastAdjustmentDate { get; init; }

    public DateOnly? CancelledFrom { get; init; }

    public PaymentPlan Plan { get; init; }

    public IReadOnlyList<ClaimRecord> Claims { get; init; } = [];

    public IReadOnlyList<CoverSegment> Segments { get; init; } = [];

    /// <summary>Total premium charged to date across all terms, net of refunds.</summary>
    public Money WrittenPremium { get; init; }

    public int EventCount { get; init; }

    [JsonIgnore]
    public bool HasPaidClaimThisTerm => Claims.Any(c => c.Term == Term && c.Status == ClaimStatus.Settled && c.Paid > Money.Zero);

    public CoverSegment? CoverOn(DateOnly date) => Segments.FirstOrDefault(s => s.From <= date && date <= s.To);

    public PolicyState Evolve(IPolicyEvent @event)
    {
        ArgumentNullException.ThrowIfNull(@event);
        var next = @event switch
        {
            QuoteIssued e => this with
            {
                Status = PolicyStatus.Quoted,
                QuoteReference = e.QuoteReference,
                Holder = e.Holder,
                Risk = e.Risk,
                Cover = e.Cover,
                NoClaimsYears = e.NoClaimsYears,
                AnnualPremium = e.Premium,
                RateVersion = e.RateVersion,
                QuoteValidUntil = e.ValidUntil,
            },
            QuoteDeclined e => this with
            {
                Status = PolicyStatus.Declined,
                QuoteReference = e.QuoteReference,
                Holder = e.Holder,
                Risk = e.Risk,
                Cover = e.Cover,
            },
            PolicyBound e => this with
            {
                Status = PolicyStatus.Live,
                PolicyNumber = e.PolicyNumber,
                Term = 1,
                Inception = e.Inception,
                Expiry = e.Expiry,
                Plan = e.Plan,
                BoundAt = e.BoundAt,
                WrittenPremium = WrittenPremium + AnnualPremium!.Gross,
                Segments = [.. Segments, new CoverSegment(1, e.Inception, e.Expiry, Cover!, Risk!, AnnualPremium.Gross)],
            },
            CoverAdjusted e => this with
            {
                Cover = e.Cover,
                Risk = e.Risk,
                AnnualPremium = e.NewAnnualPremium,
                LastAdjustmentDate = e.EffectiveDate,
                WrittenPremium = e.ChargeWaived ? WrittenPremium : WrittenPremium + e.Charge,
                Segments = [.. EndLastSegment(e.EffectiveDate), new CoverSegment(Term, e.EffectiveDate, Expiry!.Value, e.Cover, e.Risk, e.NewAnnualPremium.Gross)],
            },
            ClaimNotified e => this with
            {
                Claims = [.. Claims, new ClaimRecord(e.ClaimId, TermOn(e.LossDate), e.LossDate, e.Peril, e.Reserve, ClaimStatus.Open, Money.Zero)],
            },
            ClaimSettled e => this with
            {
                Claims = [.. Claims.Select(c => c.ClaimId == e.ClaimId ? c with { Status = ClaimStatus.Settled, Paid = e.Paid, Reserve = Money.Zero } : c)],
            },
            ClaimWithdrawn e => this with
            {
                Claims = [.. Claims.Select(c => c.ClaimId == e.ClaimId ? c with { Status = ClaimStatus.Withdrawn, Reserve = Money.Zero } : c)],
            },
            PolicyCancelled e => this with
            {
                Status = PolicyStatus.Cancelled,
                CancelledFrom = e.EffectiveDate,
                WrittenPremium = WrittenPremium - e.Refund,
                Segments = EndLastSegment(e.EffectiveDate),
            },
            PolicyRenewed e => this with
            {
                Term = e.Term,
                Inception = e.Inception,
                Expiry = e.Expiry,
                Cover = e.Cover,
                NoClaimsYears = e.NoClaimsYears,
                AnnualPremium = e.Premium,
                RateVersion = e.RateVersion,
                LastAdjustmentDate = null,
                WrittenPremium = WrittenPremium + e.Premium.Gross,
                Segments = [.. Segments, new CoverSegment(e.Term, e.Inception, e.Expiry, e.Cover, Risk!, e.Premium.Gross)],
            },
            _ => throw new ArgumentException($"Unknown event {@event.GetType().Name}.", nameof(@event)),
        };
        return next with { EventCount = EventCount + 1 };
    }

    public static PolicyState Fold(IEnumerable<IPolicyEvent> events) => events.Aggregate(Empty, (s, e) => s.Evolve(e));

    private int TermOn(DateOnly date) => Segments.LastOrDefault(s => s.From <= date && date <= s.To)?.Term ?? Term;

    /// <summary>Closes the open segment the day before <paramref name="from"/>, dropping it if that leaves it empty.</summary>
    private List<CoverSegment> EndLastSegment(DateOnly from)
    {
        var list = Segments.ToList();
        if (list.Count == 0)
        {
            return list;
        }

        var last = list[^1];
        list.RemoveAt(list.Count - 1);
        if (from > last.From)
        {
            list.Add(last with { To = from.AddDays(-1) });
        }

        return list;
    }
}
