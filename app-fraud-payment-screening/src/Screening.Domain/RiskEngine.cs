namespace Screening.Domain;

public enum Decision
{
    /// <summary>Send the payment now.</summary>
    Release,

    /// <summary>Pause it, show the customer a scam warning and queue it for an analyst.</summary>
    Hold,

    /// <summary>Stop it and ask the customer to call; a senior analyst must review before it can go.</summary>
    Block,
}

/// <summary>One reason a payment looks risky, with the points it added. These are shown to analysts verbatim.</summary>
public sealed record Signal(string Code, int Points, string Detail);

public sealed record Assessment(int Score, Decision Decision, IReadOnlyList<Signal> Signals)
{
    public bool HasSignal(string code) => Signals.Any(s => s.Code == code);
}

/// <summary>Everything the engine needs about one payment, gathered before scoring.</summary>
public sealed record ScreeningInput(
    long CustomerId,
    AccountRef Payee,
    Money Amount,
    string Reference,
    PaymentChannel Channel,
    bool NewDevice,
    DateTimeOffset At,
    CopResult Cop,
    bool PayeeIsConfirmedMule,
    AccountKind PayeeHolderKind = AccountKind.Personal);

/// <summary>Thresholds are configuration, not code, so the fraud team can tune hold rates without a release.</summary>
public sealed record RiskThresholds(int HoldAt = 40, int BlockAt = 75, int VulnerableHoldAt = 30)
{
    public static RiskThresholds Default { get; } = new();
}

/// <summary>
/// Scores a payment against a customer's behaviour and the receiving account's inbound activity. Every rule is a
/// small, explainable signal; the total picks the decision. Rules are deliberately transparent rather than a model:
/// UK firms must be able to explain to a customer and to the regulator why a payment was stopped.
/// </summary>
public static class RiskEngine
{
    public static class Codes
    {
        public const string ConfirmedMule = "CONFIRMED_MULE";
        public const string CopNoMatch = "COP_NO_MATCH";
        public const string CopClose = "COP_CLOSE_MATCH";
        public const string CopAccountType = "COP_ACCOUNT_TYPE";
        public const string CopNotFound = "COP_ACCOUNT_NOT_FOUND";
        public const string NewPayee = "NEW_PAYEE";
        public const string UnusualAmount = "UNUSUAL_AMOUNT";
        public const string HighValue = "HIGH_VALUE";
        public const string Velocity = "VELOCITY";
        public const string Escalating = "ESCALATING_TO_PAYEE";
        public const string MuleFanIn = "MULE_FAN_IN";
        public const string ScamReference = "SCAM_REFERENCE";
        public const string NewDeviceNewPayee = "NEW_DEVICE_NEW_PAYEE";
        public const string NightTime = "NIGHT_TIME";
    }

    private static readonly (string Phrase, int Points, string Typology)[] ReferencePhrases =
    [
        ("SAFE ACCOUNT", 35, "safe-account impersonation"),
        ("SECURE ACCOUNT", 30, "safe-account impersonation"),
        ("BITCOIN", 15, "investment"),
        ("CRYPTO", 15, "investment"),
        ("INVESTMENT", 15, "investment"),
        ("FOREX", 15, "investment"),
        ("HMRC", 15, "HMRC impersonation"),
        ("TAX REFUND", 15, "HMRC impersonation"),
        ("RELEASE FEE", 15, "advance fee"),
        ("LOAN FEE", 15, "advance fee"),
        ("DEPOSIT", 5, "purchase"),
        ("PUPPY", 5, "purchase"),
        ("TICKETS", 5, "purchase"),
    ];

    private static readonly TimeZoneInfo UkTime = FindUkTimeZone();

    public static Assessment Assess(
        ScreeningInput input, CustomerProfile profile, BeneficiaryActivity? payeeActivity, RiskThresholds? thresholds = null)
    {
        ArgumentNullException.ThrowIfNull(input);
        ArgumentNullException.ThrowIfNull(profile);
        thresholds ??= RiskThresholds.Default;

        var signals = new List<Signal>();
        if (input.PayeeIsConfirmedMule)
        {
            signals.Add(new Signal(Codes.ConfirmedMule, 100, "Receiving account is on the confirmed-mule list."));
        }

        AddCop(input.Cop, signals);
        var payee = profile.Payee(input.Payee.Key);
        var isNewPayee = payee is null || !payee.Trusted;
        if (isNewPayee)
        {
            signals.Add(new Signal(Codes.NewPayee, 15, payee is null ? "First payment to this account." : "No payment to this account has been released yet."));
            if (input.NewDevice)
            {
                signals.Add(new Signal(Codes.NewDeviceNewPayee, 15, $"New payee set up from a device first seen today ({input.Channel})."));
            }
        }

        AddAmount(input, profile, signals);
        AddVelocity(input, profile, signals);
        AddEscalation(input, payee, signals);
        AddFanIn(input, payeeActivity, signals);
        AddReference(input.Reference, signals);

        var local = TimeZoneInfo.ConvertTime(input.At, UkTime);
        if (local.Hour < 6)
        {
            signals.Add(new Signal(Codes.NightTime, 5, $"Made at {local:HH:mm} UK time."));
        }

        var score = Math.Min(100, signals.Sum(s => s.Points));
        var holdAt = profile.Vulnerable ? thresholds.VulnerableHoldAt : thresholds.HoldAt;
        var decision = input.PayeeIsConfirmedMule || score >= thresholds.BlockAt ? Decision.Block
            : score >= holdAt ? Decision.Hold
            : Decision.Release;
        return new Assessment(score, decision, signals);
    }

    private static void AddCop(CopResult cop, List<Signal> signals)
    {
        var signal = cop.Outcome switch
        {
            CopOutcome.NoMatch => new Signal(Codes.CopNoMatch, 35, $"Name check: no match (similarity {cop.Similarity:0.00})."),
            CopOutcome.CloseMatch => new Signal(Codes.CopClose, 12, $"Name check: close match (similarity {cop.Similarity:0.00})."),
            CopOutcome.AccountTypeMismatch => new Signal(Codes.CopAccountType, 10, "Name check: personal/business account type differs."),
            CopOutcome.AccountNotFound => new Signal(Codes.CopNotFound, 40, "Name check: receiving bank does not recognise the account."),
            _ => null,
        };
        if (signal is not null)
        {
            signals.Add(signal);
        }
    }

    private static void AddAmount(ScreeningInput input, CustomerProfile profile, List<Signal> signals)
    {
        var z = profile.AmountZScore(input.Amount);
        if (z >= 3)
        {
            signals.Add(new Signal(Codes.UnusualAmount, 20, $"{input.Amount} is {z:0.0} SD above this customer's usual payments."));
        }
        else if (z >= 2)
        {
            signals.Add(new Signal(Codes.UnusualAmount, 10, $"{input.Amount} is {z:0.0} SD above this customer's usual payments."));
        }
        else if (z is null && input.Amount >= Money.FromPounds(1_000))
        {
            signals.Add(new Signal(Codes.UnusualAmount, 10, $"{input.Amount} with little payment history to compare against."));
        }

        if (input.Amount >= Money.FromPounds(20_000))
        {
            signals.Add(new Signal(Codes.HighValue, 20, $"{input.Amount} is at or above £20,000."));
        }
        else if (input.Amount >= Money.FromPounds(5_000))
        {
            signals.Add(new Signal(Codes.HighValue, 10, $"{input.Amount} is at or above £5,000."));
        }
    }

    private static void AddVelocity(ScreeningInput input, CustomerProfile profile, List<Signal> signals)
    {
        var lastHour = profile.Recent(input.At, TimeSpan.FromHours(1)).Count();
        var lastDay = profile.Recent(input.At, TimeSpan.FromHours(24)).ToList();
        var dayValue = lastDay.Aggregate(input.Amount, (sum, e) => sum + e.Amount);
        if (lastHour >= 3)
        {
            signals.Add(new Signal(Codes.Velocity, 15, $"{lastHour + 1} payments within an hour."));
        }
        else if (lastDay.Count >= 5 && dayValue >= Money.FromPounds(2_000))
        {
            signals.Add(new Signal(Codes.Velocity, 10, $"{lastDay.Count + 1} payments worth {dayValue} in 24 hours."));
        }
    }

    /// <summary>Romance and investment scams often show rising payments to one payee as trust is built.</summary>
    private static void AddEscalation(ScreeningInput input, PayeeHistory? payee, List<Signal> signals)
    {
        if (payee is null || payee.RecentAmounts.Count < 2)
        {
            return;
        }

        var sequence = payee.RecentAmounts.Append(input.Amount).ToList();
        var rising = 0;
        for (var i = sequence.Count - 1; i > 0 && sequence[i] > sequence[i - 1]; i--)
        {
            rising++;
        }

        if (rising >= 2 && input.Amount >= Money.FromPounds(250))
        {
            signals.Add(new Signal(Codes.Escalating, 20, $"Payment {rising + 1} in a rising run to this payee."));
        }
    }

    private static void AddFanIn(ScreeningInput input, BeneficiaryActivity? activity, List<Signal> signals)
    {
        // Businesses legitimately take first payments from many new customers; mules are personal accounts.
        if (input.PayeeHolderKind == AccountKind.Business)
        {
            return;
        }

        var senders = activity?.DistinctSenders(input.At, input.CustomerId) ?? 0;
        if (senders >= 4)
        {
            signals.Add(new Signal(Codes.MuleFanIn, 30, $"{senders} other customers paid this account for the first time in 24 hours."));
        }
        else if (senders >= 2)
        {
            signals.Add(new Signal(Codes.MuleFanIn, 10, $"{senders} other customers paid this account for the first time in 24 hours."));
        }
    }

    private static void AddReference(string reference, List<Signal> signals)
    {
        var text = $" {reference.ToUpperInvariant()} ";
        var matches = ReferencePhrases.Where(p => text.Contains($" {p.Phrase} ", StringComparison.Ordinal)).ToList();
        if (matches.Count > 0)
        {
            var hit = matches.MaxBy(p => p.Points);
            signals.Add(new Signal(Codes.ScamReference, hit.Points, $"Reference mentions \"{hit.Phrase.ToLowerInvariant()}\" ({hit.Typology} scam wording)."));
        }
    }

    private static TimeZoneInfo FindUkTimeZone()
    {
        try
        {
            return TimeZoneInfo.FindSystemTimeZoneById("Europe/London");
        }
        catch (TimeZoneNotFoundException)
        {
            return TimeZoneInfo.Utc;
        }
    }
}
