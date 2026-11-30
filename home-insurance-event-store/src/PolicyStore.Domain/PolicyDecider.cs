namespace PolicyStore.Domain;

/// <summary>
/// Turns a command and the current state into new events, or refuses with a <see cref="PolicyRuleException"/>.
/// Pure functions of (state, command, context): no clock, database or randomness inside, so every rule is unit-testable.
/// </summary>
public static class PolicyDecider
{
    public static readonly TimeSpan QuoteValidity = TimeSpan.FromDays(30);
    public const int MaxDaysToInception = 90;
    public const int MaxBackdateDays = 30;
    public const int CoolingOffDays = 14;
    public const int RenewalWindowDays = 30;
    public const decimal IndexLinkingRate = 0.04m;
    public static readonly Money MinimumAdjustmentCharge = Money.FromPounds(5);
    public static readonly Money CancellationAdminFee = Money.FromPounds(30);

    public static IReadOnlyList<IPolicyEvent> Decide(PolicyState state, IPolicyCommand command, DecisionContext ctx)
    {
        ArgumentNullException.ThrowIfNull(state);
        ArgumentNullException.ThrowIfNull(ctx);
        return command switch
        {
            QuotePolicy c => Quote(state, c, ctx),
            BindPolicy c => Bind(state, c, ctx),
            AdjustCover c => Adjust(state, c, ctx),
            NotifyClaim c => Notify(state, c, ctx),
            SettleClaim c => Settle(state, c, ctx),
            WithdrawClaim c => Withdraw(state, c, ctx),
            CancelPolicy c => Cancel(state, c, ctx),
            RenewPolicy => Renew(state, ctx),
            null => throw new ArgumentNullException(nameof(command)),
            _ => throw new ArgumentException($"Unknown command {command.GetType().Name}.", nameof(command)),
        };
    }

    private static IPolicyEvent[] Quote(PolicyState state, QuotePolicy c, DecisionContext ctx)
    {
        Require(state.Status == PolicyStatus.None, "already-quoted", "This policy already has a quote.");
        var risk = c.Risk with { Postcode = RiskAddress.NormalisePostcode(c.Risk.Postcode) };
        var problems = risk.Validate(ctx.Today.Year).Concat(c.Cover.Validate()).ToList();
        if (string.IsNullOrWhiteSpace(c.Holder.Name))
        {
            problems.Add("Policyholder name is required.");
        }

        var age = Age(c.Holder.DateOfBirth, ctx.Today);
        if (age < 18)
        {
            problems.Add("The policyholder must be at least 18.");
        }

        if (c.NoClaimsYears is < 0 or > 30)
        {
            problems.Add("No-claims years must be between 0 and 30.");
        }

        Require(problems.Count == 0, "invalid-quote", string.Join(" ", problems));

        var reference = "Q" + Reference(ctx.PolicyId, "quote", 10);
        var result = PremiumCalculator.Underwrite(risk, c.Cover, c.NoClaimsYears, ctx.Rates);
        return result.Accepted
            ? [new QuoteIssued(reference, c.Holder, risk, c.Cover, c.NoClaimsYears, result.Premium!, ctx.Rates.Version, ctx.Now, ctx.Now + QuoteValidity)]
            : [new QuoteDeclined(reference, c.Holder, risk, c.Cover, result.Reasons, ctx.Now)];
    }

    private static IPolicyEvent[] Bind(PolicyState state, BindPolicy c, DecisionContext ctx)
    {
        Require(state.Status == PolicyStatus.Quoted, "not-bindable", $"Only a quoted policy can be bound (status is {state.Status}).");
        Require(ctx.Now <= state.QuoteValidUntil, "quote-expired", "The quote has expired; please requote.");
        Require(c.Inception >= ctx.Today, "inception-in-past", "Cover cannot start in the past.");
        Require(c.Inception <= ctx.Today.AddDays(MaxDaysToInception), "inception-too-far", $"Cover must start within {MaxDaysToInception} days.");
        var number = PolicyNumberFor(ctx.PolicyId);
        return [new PolicyBound(number, c.Inception, Term.ExpiryFor(c.Inception), c.Plan, ctx.Now)];
    }

    private static IPolicyEvent[] Adjust(PolicyState state, AdjustCover c, DecisionContext ctx)
    {
        RequireLive(state);
        var inception = state.Inception!.Value;
        var expiry = state.Expiry!.Value;
        Require(c.EffectiveDate >= inception && c.EffectiveDate <= expiry, "outside-term", "The change must take effect within the current term.");
        Require(c.EffectiveDate >= ctx.Today.AddDays(-MaxBackdateDays), "backdated-too-far", $"Changes can be backdated by at most {MaxBackdateDays} days.");
        Require(state.LastAdjustmentDate is null || c.EffectiveDate >= state.LastAdjustmentDate, "before-last-change",
            "A change cannot take effect before the previous change; cancel and reissue instead.");
        Require(!string.IsNullOrWhiteSpace(c.Reason), "reason-required", "Give a reason for the change.");

        var risk = c.Risk is null ? state.Risk! : c.Risk with { Postcode = RiskAddress.NormalisePostcode(c.Risk.Postcode) };
        var problems = risk.Validate(ctx.Today.Year).Concat(c.Cover.Validate()).ToList();
        Require(problems.Count == 0, "invalid-change", string.Join(" ", problems));
        Require(c.Cover != state.Cover || risk != state.Risk, "no-change", "The new cover is the same as the current cover.");

        var result = PremiumCalculator.Underwrite(risk, c.Cover, state.NoClaimsYears, ctx.Rates);
        Require(result.Accepted, "declined", string.Join(" ", result.Reasons));
        var newAnnual = result.Premium!;
        var difference = newAnnual.Gross - state.AnnualPremium!.Gross;
        var charge = Term.ProRata(difference, c.EffectiveDate, inception, expiry);
        var waived = charge.Abs() < MinimumAdjustmentCharge;
        var ipt = charge.Times(RateTable.IptRate / (1 + RateTable.IptRate));
        return [new CoverAdjusted(c.EffectiveDate, c.Cover, risk, newAnnual, charge, ipt, waived, c.Reason.Trim(), ctx.Now)];
    }

    private static IPolicyEvent[] Notify(PolicyState state, NotifyClaim c, DecisionContext ctx)
    {
        Require(state.Status is PolicyStatus.Live or PolicyStatus.Cancelled, "not-on-cover", "Claims can only be made on a policy that has been on cover.");
        Require(c.LossDate <= ctx.Today, "loss-in-future", "The loss date cannot be in the future.");
        var segment = state.CoverOn(c.LossDate);
        Require(segment is not null, "no-cover-on-date", $"There was no cover on {c.LossDate:yyyy-MM-dd}.");
        Require(c.Reserve > Money.Zero, "reserve-required", "An initial reserve above £0 is required.");
        Require(c.Peril != Peril.AccidentalDamage || segment!.Cover.AccidentalDamage, "not-covered",
            "Accidental damage was not covered on the loss date.");
        Require(!state.Claims.Any(x => x.LossDate == c.LossDate && x.Peril == c.Peril && x.Status != ClaimStatus.Withdrawn),
            "duplicate-claim", "A claim for this peril and loss date already exists.");
        var claimId = $"{state.PolicyNumber}-C{state.Claims.Count + 1:00}";
        return [new ClaimNotified(claimId, c.LossDate, c.Peril, c.Reserve, c.Description.Trim(), ctx.Now)];
    }

    private static IPolicyEvent[] Settle(PolicyState state, SettleClaim c, DecisionContext ctx)
    {
        var claim = OpenClaim(state, c.ClaimId);
        Require(!c.GrossLoss.IsNegative, "negative-loss", "The loss cannot be negative.");
        var segment = state.CoverOn(claim.LossDate)!;
        var limit = claim.Peril == Peril.Theft
            ? segment.Cover.ContentsSumInsured
            : segment.Cover.BuildingsSumInsured + segment.Cover.ContentsSumInsured;
        var excess = RateTable.CompulsoryExcess(claim.Peril) + segment.Cover.VoluntaryExcess;
        var paid = Money.Min(limit, Money.Max(Money.Zero, c.GrossLoss - excess));
        return [new ClaimSettled(claim.ClaimId, c.GrossLoss, excess, paid, ctx.Now)];
    }

    private static IPolicyEvent[] Withdraw(PolicyState state, WithdrawClaim c, DecisionContext ctx)
    {
        var claim = OpenClaim(state, c.ClaimId);
        return [new ClaimWithdrawn(claim.ClaimId, c.Reason.Trim(), ctx.Now)];
    }

    private static IPolicyEvent[] Cancel(PolicyState state, CancelPolicy c, DecisionContext ctx)
    {
        RequireLive(state);
        var inception = state.Inception!.Value;
        var expiry = state.Expiry!.Value;
        Require(c.EffectiveDate >= inception && c.EffectiveDate <= expiry, "outside-term", "Cancellation must take effect within the current term.");
        Require(c.EffectiveDate >= ctx.Today.AddDays(-MaxBackdateDays), "backdated-too-far", $"Cancellation can be backdated by at most {MaxBackdateDays} days.");
        Require(state.LastAdjustmentDate is null || c.EffectiveDate >= state.LastAdjustmentDate, "before-last-change",
            "Cancellation cannot take effect before the latest change.");
        Require(!state.Claims.Any(x => x.Status == ClaimStatus.Open), "open-claim", "Settle or withdraw open claims before cancelling.");

        var coolingOff = state.Term == 1 && ctx.Now <= state.BoundAt!.Value.AddDays(CoolingOffDays);
        var unused = Term.ProRata(state.AnnualPremium!.Gross, c.EffectiveDate, inception, expiry);
        Money refund, fee;
        if (coolingOff)
        {
            (refund, fee) = (unused, Money.Zero);
        }
        else if (state.HasPaidClaimThisTerm)
        {
            (refund, fee) = (Money.Zero, Money.Zero);
        }
        else
        {
            fee = Money.Min(CancellationAdminFee, unused);
            refund = unused - fee;
        }

        return [new PolicyCancelled(c.EffectiveDate, c.Reason.Trim(), coolingOff, refund, fee, ctx.Now)];
    }

    private static IPolicyEvent[] Renew(PolicyState state, DecisionContext ctx)
    {
        RequireLive(state);
        var expiry = state.Expiry!.Value;
        Require(ctx.Today >= expiry.AddDays(-RenewalWindowDays) && ctx.Today <= expiry, "outside-renewal-window",
            $"Renewal opens {RenewalWindowDays} days before expiry ({expiry:yyyy-MM-dd}).");

        // Step-back: a claim-free year earns a year of NCD; a paid claim costs two.
        var ncd = state.HasPaidClaimThisTerm ? Math.Max(0, state.NoClaimsYears - 2) : Math.Min(30, state.NoClaimsYears + 1);
        var cover = state.Cover!.IndexLinked(IndexLinkingRate);
        var result = PremiumCalculator.Underwrite(state.Risk!, cover, ncd, ctx.Rates);
        Require(result.Accepted, "declined-at-renewal", string.Join(" ", result.Reasons));
        var inception = expiry.AddDays(1);
        return [new PolicyRenewed(state.Term + 1, inception, Term.ExpiryFor(inception), cover, ncd, result.Premium!, ctx.Rates.Version, ctx.Now)];
    }

    /// <summary>A short, stable reference derived from the policy id (hashing spreads sequential ids apart).</summary>
    public static string PolicyNumberFor(Guid policyId) => "HH" + Reference(policyId, "policy", 8);

    private static string Reference(Guid id, string purpose, int length)
    {
        var hash = System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes($"{purpose}:{id:N}"));
        return Convert.ToHexString(hash)[..length];
    }

    private static ClaimRecord OpenClaim(PolicyState state, string claimId)
    {
        var claim = state.Claims.FirstOrDefault(c => string.Equals(c.ClaimId, claimId, StringComparison.OrdinalIgnoreCase));
        Require(claim is not null, "unknown-claim", $"Claim {claimId} does not exist on this policy.");
        Require(claim!.Status == ClaimStatus.Open, "claim-closed", $"Claim {claim.ClaimId} is already {claim.Status}.");
        return claim;
    }

    private static void RequireLive(PolicyState state) =>
        Require(state.Status == PolicyStatus.Live, "not-live", $"The policy must be live (status is {state.Status}).");

    private static int Age(DateOnly dob, DateOnly today)
    {
        var age = today.Year - dob.Year;
        return dob.AddYears(age) > today ? age - 1 : age;
    }

    private static void Require(bool condition, string code, string message)
    {
        if (!condition)
        {
            throw new PolicyRuleException(code, message);
        }
    }
}
