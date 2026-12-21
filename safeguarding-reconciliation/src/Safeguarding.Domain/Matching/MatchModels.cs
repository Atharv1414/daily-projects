namespace Safeguarding.Domain.Matching;

/// <summary>The rules, strongest evidence first. A later rule only sees what the earlier ones left open.</summary>
public enum MatchRule
{
    Reference,
    BatchReference,
    TruncatedReference,
    ReferenceTotal,
    AmountAndDate,
    CutOffWindow,
    CutOffWindowLessOne,
    SubsetSum,
    Manual,
}

/// <param name="ExpectedCoincidences">
/// How many wrong combinations would be expected to hit the bank's amount by luck. Zero for rules that use a reference.
/// </param>
public sealed record MatchGroup(
    MatchRule Rule,
    IReadOnlyList<long> CashIds,
    IReadOnlyList<long> BankIds,
    double ExpectedCoincidences = 0);

/// <summary>Why a combined bank line was left for a person.</summary>
public enum RefusalReason
{
    /// <summary>Two or more combinations add up to the amount, so picking one would be a guess.</summary>
    SeveralAnswers,

    /// <summary>One combination adds up, but so many were tried that it could easily be luck.</summary>
    WeakEvidence,

    /// <summary>Two bank lines both laid claim to the same cashbook line.</summary>
    Contested,
}

public sealed record Refusal(long BankId, RefusalReason Reason, MatchRule Rule, double ExpectedCoincidences);

public sealed record MatchResult(
    IReadOnlyList<MatchGroup> Groups,
    IReadOnlyList<CashItem> OpenCash,
    IReadOnlyList<BankItem> OpenBank,
    IReadOnlyList<Refusal> Refusals);

public sealed record MatchingOptions
{
    public static readonly MatchingOptions Default = new();

    /// <summary>Longest gap, in working days, between the cashbook date and the bank date.</summary>
    public int MaxSettlementDays { get; init; } = 3;

    /// <summary>A combination is accepted only if fewer wrong ones than this would be expected by luck.</summary>
    public double MaxExpectedCoincidences { get; init; } = 0.05;

    /// <summary>The subset search doubles in cost for every two candidates, so it is capped.</summary>
    public int MaxSubsetCandidates { get; init; } = 30;

    /// <summary>
    /// Off only for the comparison in the README: take the first combination that adds up, as many
    /// spreadsheet macros do.
    /// </summary>
    public bool RefuseWeakEvidence { get; init; } = true;
}
