namespace PolicyStore.Domain;

/// <summary>
/// Facts about one policy, in the order they happened. Events are never updated or deleted; a mistake is
/// corrected by a later event. Each event carries the business time it applies from as well as when it was recorded.
/// </summary>
public interface IPolicyEvent;

public sealed record QuoteIssued(
    string QuoteReference,
    PolicyHolder Holder,
    RiskAddress Risk,
    Cover Cover,
    int NoClaimsYears,
    PremiumBreakdown Premium,
    string RateVersion,
    DateTimeOffset QuotedAt,
    DateTimeOffset ValidUntil) : IPolicyEvent;

public sealed record QuoteDeclined(
    string QuoteReference,
    PolicyHolder Holder,
    RiskAddress Risk,
    Cover Cover,
    IReadOnlyList<string> Reasons,
    DateTimeOffset DeclinedAt) : IPolicyEvent;

public sealed record PolicyBound(
    string PolicyNumber,
    DateOnly Inception,
    DateOnly Expiry,
    PaymentPlan Plan,
    DateTimeOffset BoundAt) : IPolicyEvent;

/// <summary>A mid-term adjustment. <see cref="Charge"/> is positive for an extra premium and negative for a return.</summary>
public sealed record CoverAdjusted(
    DateOnly EffectiveDate,
    Cover Cover,
    RiskAddress Risk,
    PremiumBreakdown NewAnnualPremium,
    Money Charge,
    Money ChargeIpt,
    bool ChargeWaived,
    string Reason,
    DateTimeOffset AdjustedAt) : IPolicyEvent;

public sealed record ClaimNotified(
    string ClaimId,
    DateOnly LossDate,
    Peril Peril,
    Money Reserve,
    string Description,
    DateTimeOffset NotifiedAt) : IPolicyEvent;

public sealed record ClaimSettled(
    string ClaimId,
    Money GrossLoss,
    Money Excess,
    Money Paid,
    DateTimeOffset SettledAt) : IPolicyEvent;

public sealed record ClaimWithdrawn(string ClaimId, string Reason, DateTimeOffset WithdrawnAt) : IPolicyEvent;

/// <summary>Cover stops at the start of <see cref="EffectiveDate"/>.</summary>
public sealed record PolicyCancelled(
    DateOnly EffectiveDate,
    string Reason,
    bool CoolingOff,
    Money Refund,
    Money AdminFee,
    DateTimeOffset CancelledAt) : IPolicyEvent;

public sealed record PolicyRenewed(
    int Term,
    DateOnly Inception,
    DateOnly Expiry,
    Cover Cover,
    int NoClaimsYears,
    PremiumBreakdown Premium,
    string RateVersion,
    DateTimeOffset RenewedAt) : IPolicyEvent;
