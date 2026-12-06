namespace MobileRating.Domain;

/// <summary>What a usage record is charged as; also the grouping used on the bill.</summary>
public enum ChargeCategory
{
    UkCalls,
    UkTexts,
    UkData,
    Emergency,
    FreeToCaller,
    PersonalNumbers,
    ServiceNumbers,
    PremiumRate,
    International,
    EuRoaming,
    RestOfWorldRoaming,
    Unroutable,
}

/// <summary>The outcome of rating one record.</summary>
public enum RatingOutcome
{
    /// <summary>Rated normally (possibly partly or fully from the allowance).</summary>
    Rated,

    /// <summary>Zero-rated by regulation (999/112, 080, 116, 111).</summary>
    Free,

    /// <summary>Charge truncated because the customer's spend cap was reached during this record.</summary>
    CappedPartial,

    /// <summary>Nothing charged or consumed: premium barring, spend cap already reached, or an unroutable number.</summary>
    Barred,
}

/// <summary>A rated usage record.</summary>
/// <param name="FromAllowance">Units (seconds, texts or bytes) taken from the inclusive allowance.</param>
/// <param name="Chargeable">Units charged out of bundle.</param>
/// <param name="Charge">Usage charge in pounds (VAT inclusive, 4 dp).</param>
/// <param name="PassFee">EU daily pass fee triggered by this record, if any.</param>
public sealed record RatedEvent(
    string Source,
    string EventId,
    string Msisdn,
    DateTimeOffset StartedAt,
    UsageType Type,
    ChargeCategory Category,
    long Quantity,
    long FromAllowance,
    long Chargeable,
    decimal Charge,
    decimal PassFee,
    RatingOutcome Outcome,
    string? Note)
{
    public decimal Total => Charge + PassFee;
}

/// <summary>
/// The rating function: a pure, deterministic transformation of (record, plan, subscriber, state) into a rated
/// record and an updated state. It performs no I/O, which is what makes re-rating and the property-style tests cheap.
/// </summary>
public static class Rater
{
    public const long BytesPerMb = 1024 * 1024;
    public const long DataRoundingBytes = 1024;
    public const int MinimumChargeSeconds = 60;

    public static RatedEvent Rate(UsageEvent e, Plan plan, Subscriber subscriber, CycleState state)
    {
        ArgumentNullException.ThrowIfNull(e);
        ArgumentNullException.ThrowIfNull(plan);
        ArgumentNullException.ThrowIfNull(subscriber);
        ArgumentNullException.ThrowIfNull(state);

        var zone = Roaming.ZoneFor(e.Country);
        var draft = e.Type == UsageType.Data ? RateData(e, plan, zone, state) : RateVoiceOrSms(e, plan, subscriber, zone, state);

        // A pass is due on the first chargeable roaming record of each UK calendar day.
        decimal passFee = 0m;
        DateOnly? passDay = null;
        if (zone == RoamingZone.Europe && !plan.EuRoamingIncluded && draft.Outcome == RatingOutcome.Rated)
        {
            var day = BillingCycle.UkDate(e.StartedAt);
            if (!state.EuPassDays.Contains(day))
            {
                passFee = plan.Rates.EuDailyPass;
                passDay = day;
            }
        }

        var result = ApplySpendCap(e, draft, passFee, subscriber, state);
        if (result.Outcome != RatingOutcome.Barred)
        {
            Commit(state, e, zone, result, passDay is not null && result.PassFee > 0 ? passDay : null);
        }

        state.LastEventAt = e.StartedAt;
        state.LastEventId = e.EventId;
        state.EventsRated++;
        return result;
    }

    private static RatedEvent RateData(UsageEvent e, Plan plan, RoamingZone zone, CycleState state)
    {
        var rates = plan.Rates;
        if (zone == RoamingZone.RestOfWorld)
        {
            var billable = RoundUp(e.Quantity, DataRoundingBytes);
            return Draft(e, ChargeCategory.RestOfWorldRoaming, 0, billable, Money(billable * rates.RowPerMb / BytesPerMb), null);
        }

        var (fromAllowance, chargeable) = Split(e.Quantity, plan.Allowances.UnlimitedData ? -1 : plan.Allowances.DataMb * BytesPerMb, state.DataBytesUsed);
        var charge = Money(RoundUp(chargeable, DataRoundingBytes) * rates.UkPerMb / BytesPerMb);
        string? note = null;

        if (zone == RoamingZone.Europe && plan.EuRoamingIncluded)
        {
            // Fair use applies to data used in Europe; above it a per-MB surcharge is added on top of the allowance.
            var fairUseBytes = plan.EuFairUseMb * BytesPerMb;
            var overFairUse = Math.Max(0, state.EuDataBytesUsed + e.Quantity - Math.Max(fairUseBytes, state.EuDataBytesUsed));
            if (overFairUse > 0)
            {
                charge += Money(RoundUp(overFairUse, DataRoundingBytes) * rates.EuFairUseSurchargePerMb / BytesPerMb);
                note = "EU fair-use surcharge";
            }
        }

        var category = zone == RoamingZone.Europe ? ChargeCategory.EuRoaming : ChargeCategory.UkData;
        return Draft(e, category, fromAllowance, chargeable, charge, note);
    }

    private static RatedEvent RateVoiceOrSms(UsageEvent e, Plan plan, Subscriber subscriber, RoamingZone zone, CycleState state)
    {
        var rates = plan.Rates;
        var destination = NumberPlan.Classify(e.CalledNumber);
        var isVoice = e.Type == UsageType.Voice;

        if (destination.Kind == DestinationKind.Emergency)
        {
            return Draft(e, ChargeCategory.Emergency, 0, 0, 0m, null, RatingOutcome.Free);
        }

        if (destination.Kind == DestinationKind.Invalid)
        {
            return Draft(e, ChargeCategory.Unroutable, 0, 0, 0m, "unroutable destination", RatingOutcome.Barred);
        }

        if (zone == RoamingZone.RestOfWorld)
        {
            var price = isVoice ? PerSecond(e.Quantity, rates.RowPerMinute, minimum: true) : e.Quantity * rates.RowPerText;
            return Draft(e, ChargeCategory.RestOfWorldRoaming, 0, e.Quantity, Money(price), null);
        }

        // In Europe the plan's UK rules apply (roam-like-home, or a daily pass that unlocks it).
        var category = zone == RoamingZone.Europe ? ChargeCategory.EuRoaming : (ChargeCategory?)null;

        switch (destination.Kind)
        {
            case DestinationKind.FreeToCaller:
                return Draft(e, ChargeCategory.FreeToCaller, 0, 0, 0m, null, RatingOutcome.Free);

            case DestinationKind.UkGeographic or DestinationKind.UkMobile:
                if (isVoice)
                {
                    var limit = plan.Allowances.UnlimitedMinutes ? -1 : plan.Allowances.Minutes * 60L;
                    var (allowance, chargeable) = Split(e.Quantity, limit, state.VoiceSecondsUsed);
                    var price = PerSecond(chargeable, rates.UkPerMinute, minimum: allowance == 0);
                    return Draft(e, category ?? ChargeCategory.UkCalls, allowance, chargeable, Money(price), null);
                }
                else
                {
                    var limit = plan.Allowances.UnlimitedTexts ? -1 : plan.Allowances.Texts;
                    var (allowance, chargeable) = Split(e.Quantity, limit, state.TextsUsed);
                    return Draft(e, category ?? ChargeCategory.UkTexts, allowance, chargeable, Money(chargeable * rates.UkPerText), null);
                }

            case DestinationKind.PersonalNumber:
                return Draft(e, ChargeCategory.PersonalNumbers, 0, e.Quantity,
                    Money(isVoice ? PerSecond(e.Quantity, rates.PersonalNumberPerMinute, true) : e.Quantity * rates.UkPerText), null);

            case DestinationKind.NonGeographic or DestinationKind.PremiumRate:
                if (destination.Kind == DestinationKind.PremiumRate && !subscriber.PremiumOptIn)
                {
                    return Draft(e, ChargeCategory.PremiumRate, 0, 0, 0m, "premium-rate barred", RatingOutcome.Barred);
                }

                // Ofcom unbundled tariff: our access charge plus the number holder's service charge.
                var perMinute = rates.AccessChargePerMinute + destination.ServiceChargePerMinute;
                var cat = destination.Kind == DestinationKind.PremiumRate ? ChargeCategory.PremiumRate : ChargeCategory.ServiceNumbers;
                return Draft(e, cat, 0, e.Quantity,
                    Money(isVoice ? PerSecond(e.Quantity, perMinute, true) : e.Quantity * rates.UkPerText), "access + service charge");

            default: // international
                var intl = destination.Kind == DestinationKind.InternationalZoneA ? rates.IntlZoneAPerMinute : rates.IntlZoneBPerMinute;
                return Draft(e, ChargeCategory.International, 0, e.Quantity,
                    Money(isVoice ? PerSecond(e.Quantity, intl, true) : e.Quantity * rates.IntlPerText), null);
        }
    }

    private static RatedEvent ApplySpendCap(UsageEvent e, RatedEvent draft, decimal passFee, Subscriber subscriber, CycleState state)
    {
        var withPass = draft with { PassFee = passFee };
        var total = withPass.Total;
        if (total == 0m || draft.Outcome is RatingOutcome.Barred or RatingOutcome.Free)
        {
            return withPass;
        }

        if (subscriber.SpendCap is not { } cap)
        {
            return withPass;
        }

        if (state.CapReached || state.ChargesToDate >= cap)
        {
            return draft.FromAllowance > 0
                ? withPass with { Chargeable = 0, Charge = 0m, PassFee = 0m, Outcome = RatingOutcome.CappedPartial, Note = "spend cap reached" }
                : withPass with { FromAllowance = 0, Chargeable = 0, Charge = 0m, PassFee = 0m, Outcome = RatingOutcome.Barred, Note = "spend cap reached" };
        }

        var headroom = cap - state.ChargesToDate;
        if (total <= headroom)
        {
            return withPass;
        }

        // The network cuts the session when the cap is hit; charge exactly the remaining headroom.
        var pass = Math.Min(passFee, headroom);
        return withPass with
        {
            PassFee = pass,
            Charge = headroom - pass,
            Outcome = RatingOutcome.CappedPartial,
            Note = $"spend cap of £{cap:0.00} reached",
        };
    }

    private static void Commit(CycleState state, UsageEvent e, RoamingZone zone, RatedEvent r, DateOnly? passDay)
    {
        switch (e.Type)
        {
            case UsageType.Voice:
                state.VoiceSecondsUsed += r.FromAllowance;
                break;
            case UsageType.Sms:
                state.TextsUsed += (int)r.FromAllowance;
                break;
            default:
                state.DataBytesUsed += r.FromAllowance;
                if (zone == RoamingZone.Europe)
                {
                    state.EuDataBytesUsed += r.FromAllowance + r.Chargeable;
                }

                break;
        }

        state.ChargesToDate += r.Total;
        if (r.Outcome == RatingOutcome.CappedPartial)
        {
            state.CapReached = true;
        }

        if (passDay is { } day)
        {
            state.EuPassDays.Add(day);
        }
    }

    /// <summary>Splits a quantity into (from allowance, chargeable) given a limit (-1 = unlimited) and usage so far.</summary>
    internal static (long FromAllowance, long Chargeable) Split(long quantity, long limit, long used)
    {
        if (limit < 0)
        {
            return (quantity, 0);
        }

        var remaining = Math.Max(0, limit - used);
        var fromAllowance = Math.Min(quantity, remaining);
        return (fromAllowance, quantity - fromAllowance);
    }

    /// <summary>Per-second pricing; whole out-of-bundle calls carry a one-minute minimum charge.</summary>
    internal static decimal PerSecond(long seconds, decimal perMinute, bool minimum)
    {
        if (seconds <= 0)
        {
            return 0m;
        }

        var billable = minimum ? Math.Max(seconds, MinimumChargeSeconds) : seconds;
        return billable * perMinute / 60m;
    }

    internal static long RoundUp(long value, long unit) => value <= 0 ? 0 : (value + unit - 1) / unit * unit;

    internal static decimal Money(decimal amount) => Math.Round(amount, 4, MidpointRounding.AwayFromZero);

    private static RatedEvent Draft(
        UsageEvent e, ChargeCategory category, long fromAllowance, long chargeable, decimal charge, string? note,
        RatingOutcome outcome = RatingOutcome.Rated) =>
        new(e.Source, e.EventId, e.Msisdn, e.StartedAt, e.Type, category, e.Quantity, fromAllowance, chargeable, charge, 0m, outcome, note);
}
