namespace Screening.Domain;

public enum PaymentRail
{
    FasterPayments,
    Chaps,
    Card,
    InternalTransfer,
}

/// <summary>One payment the customer says they were tricked into making.</summary>
public sealed record ClaimedPayment(Guid PaymentId, Money Amount, DateTimeOffset At, PaymentRail Rail, string ReceivingPsp, bool ToOwnAccount);

public sealed record ClaimFacts(
    DateTimeOffset ReportedAt,
    IReadOnlyList<ClaimedPayment> Payments,
    bool Vulnerable,
    bool FirstPartyFraud,
    bool GrossNegligence,
    bool ReportedAfterOtherPspPaid = false);

public sealed record PspShare(string Psp, Money Amount);

public sealed record ReimbursementDecision(
    bool Eligible,
    Money Claimed,
    Money InScope,
    Money Excess,
    Money Reimbursed,
    IReadOnlyList<PspShare> ReceivingShares,
    Money SendingShare,
    DateOnly DecideBy,
    IReadOnlyList<string> Notes);

/// <summary>Settings from the PSR's APP scam reimbursement rules; kept as options because the PSR revises them.</summary>
public sealed record ReimbursementPolicy(
    long MaxPence = 8_500_000,
    long ExcessPence = 10_000,
    int ClaimWindowMonths = 13,
    int DecisionBusinessDays = 5)
{
    public static readonly DateTimeOffset RulesStart = new(2024, 10, 7, 0, 0, 0, TimeSpan.Zero);

    public static ReimbursementPolicy Default { get; } = new();
}

/// <summary>
/// Applies the UK authorised push payment (APP) scam reimbursement requirement, in force since 7 October 2024:
/// Faster Payments and CHAPS to someone else's account, claimed within 13 months of the last payment, capped at
/// £85,000, with an optional excess of up to £100 that may not be applied to vulnerable customers. The cost is split
/// 50:50 between the sending bank and the receiving banks, the receiving half in proportion to what each received.
/// </summary>
public static class ReimbursementCalculator
{
    public static ReimbursementDecision Decide(ClaimFacts facts, ReimbursementPolicy? policy = null)
    {
        ArgumentNullException.ThrowIfNull(facts);
        policy ??= ReimbursementPolicy.Default;
        var notes = new List<string>();
        var claimed = facts.Payments.Aggregate(Money.Zero, (s, p) => s + p.Amount);
        var decideBy = AddBusinessDays(DateOnly.FromDateTime(facts.ReportedAt.UtcDateTime), policy.DecisionBusinessDays);

        ReimbursementDecision Reject(string why)
        {
            notes.Add(why);
            return new ReimbursementDecision(false, claimed, Money.Zero, Money.Zero, Money.Zero, [], Money.Zero, decideBy, notes);
        }

        if (facts.Payments.Count == 0)
        {
            return Reject("No payments were claimed.");
        }

        if (facts.FirstPartyFraud)
        {
            return Reject("First-party fraud: the customer was not the victim.");
        }

        var inScope = new List<ClaimedPayment>();
        foreach (var p in facts.Payments.OrderBy(p => p.At))
        {
            var why = p switch
            {
                { Rail: not (PaymentRail.FasterPayments or PaymentRail.Chaps) } => $"{p.PaymentId}: {p.Rail} is not covered (only Faster Payments and CHAPS).",
                { ToOwnAccount: true } => $"{p.PaymentId}: paid to the customer's own account.",
                _ when p.At < ReimbursementPolicy.RulesStart => $"{p.PaymentId}: made before the rules started on 7 October 2024.",
                _ when p.At > facts.ReportedAt => $"{p.PaymentId}: dated after the claim was reported.",
                _ => null,
            };
            if (why is null)
            {
                inScope.Add(p);
            }
            else
            {
                notes.Add(why);
            }
        }

        if (inScope.Count == 0)
        {
            return Reject("None of the payments are in scope.");
        }

        var last = inScope.Max(p => p.At);
        if (facts.ReportedAt > last.AddMonths(policy.ClaimWindowMonths))
        {
            return Reject($"Reported more than {policy.ClaimWindowMonths} months after the last payment.");
        }

        if (facts.GrossNegligence && !facts.Vulnerable)
        {
            return Reject("Consumer standard of caution not met (gross negligence).");
        }

        if (facts.GrossNegligence)
        {
            notes.Add("Gross negligence set aside: the customer is vulnerable.");
        }

        var scopeTotal = inScope.Aggregate(Money.Zero, (s, p) => s + p.Amount);
        var capped = Money.Min(scopeTotal, new Money(policy.MaxPence));
        if (capped < scopeTotal)
        {
            notes.Add($"Capped at {new Money(policy.MaxPence)}.");
        }

        var excess = facts.Vulnerable ? Money.Zero : Money.Min(new Money(policy.ExcessPence), capped);
        if (facts.Vulnerable)
        {
            notes.Add("No excess: the customer is vulnerable.");
        }

        var reimbursed = capped - excess;
        var receivingHalf = new Money(reimbursed.Pence / 2);
        var sendingHalf = reimbursed - receivingHalf;
        var byPsp = inScope.GroupBy(p => p.ReceivingPsp, StringComparer.Ordinal)
            .Select(g => (Psp: g.Key, Received: g.Sum(p => p.Amount.Pence)))
            .OrderBy(g => g.Psp, StringComparer.Ordinal)
            .ToList();
        var shares = receivingHalf.Pence == 0
            ? byPsp.Select(g => new PspShare(g.Psp, Money.Zero)).ToList()
            : [.. Money.Allocate(receivingHalf, [.. byPsp.Select(g => g.Received)]).Zip(byPsp, (m, g) => new PspShare(g.Psp, m))];

        return new ReimbursementDecision(true, claimed, scopeTotal, excess, reimbursed, shares, sendingHalf, decideBy, notes);
    }

    /// <summary>Counts forward over weekdays only. Bank holidays are not modelled (a documented limitation).</summary>
    public static DateOnly AddBusinessDays(DateOnly start, int days)
    {
        var date = start;
        while (days > 0)
        {
            date = date.AddDays(1);
            if (date.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday))
            {
                days--;
            }
        }

        return date;
    }
}
