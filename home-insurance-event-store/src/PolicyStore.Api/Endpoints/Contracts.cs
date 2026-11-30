using PolicyStore.Application;
using PolicyStore.Domain;

namespace PolicyStore.Api.Endpoints;

/// <summary>Amounts in requests and responses are pounds; inside the system they are whole pence.</summary>
public sealed record QuoteRequest(
    string HolderName,
    DateOnly DateOfBirth,
    string Email,
    string Postcode,
    PropertyType PropertyType,
    int YearBuilt,
    int Bedrooms,
    FloodRisk FloodRisk,
    decimal BuildingsSumInsured,
    decimal ContentsSumInsured,
    decimal VoluntaryExcess,
    bool AccidentalDamage,
    int NoClaimsYears)
{
    public QuotePolicy ToCommand()
    {
        var errors = new Dictionary<string, string[]>(StringComparer.Ordinal);
        if (string.IsNullOrWhiteSpace(HolderName) || HolderName.Length > 120)
        {
            errors["holderName"] = ["Name is required (at most 120 characters)."];
        }

        if (string.IsNullOrWhiteSpace(Email) || !Email.Contains('@', StringComparison.Ordinal))
        {
            errors["email"] = ["A valid email address is required."];
        }

        foreach (var (field, value) in new[] { ("buildingsSumInsured", BuildingsSumInsured), ("contentsSumInsured", ContentsSumInsured), ("voluntaryExcess", VoluntaryExcess) })
        {
            if (value < 0 || decimal.Round(value, 2) != value)
            {
                errors[field] = ["Must be a non-negative amount in pounds and pence."];
            }
        }

        if (errors.Count > 0)
        {
            throw new InputValidationException(errors);
        }

        return new QuotePolicy(
            new PolicyHolder(HolderName.Trim(), DateOfBirth, Email.Trim()),
            new RiskAddress(Postcode ?? "", PropertyType, YearBuilt, Bedrooms, FloodRisk),
            new Cover(Money.FromPounds(BuildingsSumInsured), Money.FromPounds(ContentsSumInsured), Money.FromPounds(VoluntaryExcess), AccidentalDamage),
            NoClaimsYears);
    }
}

public sealed record BindRequest(DateOnly Inception, PaymentPlan Plan);

public sealed record AdjustRequest(
    DateOnly EffectiveDate,
    decimal BuildingsSumInsured,
    decimal ContentsSumInsured,
    decimal VoluntaryExcess,
    bool AccidentalDamage,
    string Reason,
    string? NewPostcode = null,
    FloodRisk? NewFloodRisk = null);

public sealed record ClaimRequest(DateOnly LossDate, Peril Peril, decimal Reserve, string Description);

public sealed record SettleRequest(decimal GrossLoss);

public sealed record WithdrawRequest(string Reason);

public sealed record CancelRequest(DateOnly EffectiveDate, string Reason);

public sealed record PremiumView(decimal Net, decimal Ipt, decimal Gross, IReadOnlyList<StepView> Steps);

public sealed record StepView(string Description, decimal Factor, decimal Running);

public sealed record CoverView(decimal BuildingsSumInsured, decimal ContentsSumInsured, decimal VoluntaryExcess, bool AccidentalDamage);

public sealed record ClaimView(string ClaimId, int Term, DateOnly LossDate, Peril Peril, decimal Reserve, ClaimStatus Status, decimal Paid);

public sealed record SegmentView(int Term, DateOnly From, DateOnly To, CoverView Cover, string Postcode, decimal AnnualGross);

public sealed record PolicyView(
    Guid PolicyId,
    int Version,
    PolicyStatus Status,
    string? QuoteReference,
    string? PolicyNumber,
    string? HolderName,
    string? Postcode,
    PropertyType? PropertyType,
    CoverView? Cover,
    PremiumView? AnnualPremium,
    string? RateVersion,
    int NoClaimsYears,
    int Term,
    DateOnly? Inception,
    DateOnly? Expiry,
    DateOnly? CancelledFrom,
    decimal WrittenPremium,
    IReadOnlyList<ClaimView> Claims,
    IReadOnlyList<SegmentView> CoverHistory)
{
    public static PolicyView From(Guid id, int version, PolicyState s)
    {
        ArgumentNullException.ThrowIfNull(s);
        return new PolicyView(
            id, version, s.Status, s.QuoteReference, s.PolicyNumber, s.Holder?.Name, s.Risk?.Postcode, s.Risk?.PropertyType,
            s.Cover is null ? null : ToView(s.Cover),
            s.AnnualPremium is null ? null : new PremiumView(s.AnnualPremium.Net.Pounds, s.AnnualPremium.Ipt.Pounds, s.AnnualPremium.Gross.Pounds,
                [.. s.AnnualPremium.Steps.Select(x => new StepView(x.Description, x.Factor, x.Running.Pounds))]),
            s.RateVersion, s.NoClaimsYears, s.Term, s.Inception, s.Expiry, s.CancelledFrom, s.WrittenPremium.Pounds,
            [.. s.Claims.Select(c => new ClaimView(c.ClaimId, c.Term, c.LossDate, c.Peril, c.Reserve.Pounds, c.Status, c.Paid.Pounds))],
            [.. s.Segments.Select(ToView)]);
    }

    public static CoverView ToView(Cover c)
    {
        ArgumentNullException.ThrowIfNull(c);
        return new(c.BuildingsSumInsured.Pounds, c.ContentsSumInsured.Pounds, c.VoluntaryExcess.Pounds, c.AccidentalDamage);
    }

    public static SegmentView ToView(CoverSegment s)
    {
        ArgumentNullException.ThrowIfNull(s);
        return new(s.Term, s.From, s.To, ToView(s.Cover), s.Risk.Postcode, s.AnnualGross.Pounds);
    }
}

public sealed record EventView(string Type, object Data);

public sealed record CommandResponse(Guid PolicyId, int Version, long Position, bool Duplicate, IReadOnlyList<EventView> Events, PolicyView Policy);

public sealed record HistoryEntry(int Version, long Position, string Type, int SchemaVersion, DateTimeOffset RecordedAt, string Actor, object Data);
