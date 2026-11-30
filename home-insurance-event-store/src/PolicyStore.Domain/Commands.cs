namespace PolicyStore.Domain;

public interface IPolicyCommand;

public sealed record QuotePolicy(PolicyHolder Holder, RiskAddress Risk, Cover Cover, int NoClaimsYears) : IPolicyCommand;

public sealed record BindPolicy(DateOnly Inception, PaymentPlan Plan) : IPolicyCommand;

public sealed record AdjustCover(DateOnly EffectiveDate, Cover Cover, RiskAddress? Risk, string Reason) : IPolicyCommand;

public sealed record NotifyClaim(DateOnly LossDate, Peril Peril, Money Reserve, string Description) : IPolicyCommand;

public sealed record SettleClaim(string ClaimId, Money GrossLoss) : IPolicyCommand;

public sealed record WithdrawClaim(string ClaimId, string Reason) : IPolicyCommand;

public sealed record CancelPolicy(DateOnly EffectiveDate, string Reason) : IPolicyCommand;

public sealed record RenewPolicy : IPolicyCommand;

/// <summary>A business rule said no. Carries a stable code so clients can react without parsing text.</summary>
public sealed class PolicyRuleException(string code, string message) : Exception(message)
{
    public string Code { get; } = code;
}

/// <summary>Everything a decision needs from outside the aggregate, passed in so decisions stay pure.</summary>
public sealed record DecisionContext(Guid PolicyId, DateTimeOffset Now, RateTable Rates)
{
    public DateOnly Today => DateOnly.FromDateTime(Now.UtcDateTime);
}
