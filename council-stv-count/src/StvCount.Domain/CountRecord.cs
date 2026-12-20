using System.Collections.Immutable;

namespace StvCount.Domain;

public enum StageKind
{
    FirstPreferences,
    SurplusTransfer,
    Exclusion,
    LastVacancies,
}

public enum TieResolution
{
    NotTied,
    EarlierStage,
    Lot,
}

public enum LotPurpose
{
    /// <summary>The drawn candidate's surplus is transferred first (rule 50(3)).</summary>
    SurplusOrder,

    /// <summary>The drawn candidate is excluded (rule 52(2)).</summary>
    Exclusion,
}

/// <summary>A lot the returning officer has drawn, replayed by every later run of the same count.</summary>
public sealed record DrawnLot(int Stage, LotPurpose Purpose, ImmutableArray<int> Tied, int Chosen);

/// <summary>A tie that the rules leave to chance. The count stops here until somebody draws it.</summary>
public sealed record PendingLot(int Stage, LotPurpose Purpose, ImmutableArray<int> Tied);

/// <summary>The state of the count at the end of one stage.</summary>
/// <param name="Number">One-based stage number.</param>
/// <param name="Kind"></param>
/// <param name="Subject">The candidate whose papers moved or who was excluded, if any.</param>
/// <param name="Tie"></param>
/// <param name="PapersMoved"></param>
/// <param name="Totals">Votes credited to each candidate, by ballot-paper position.</param>
/// <param name="NonTransferable">Value of papers with no further available preference, cumulative.</param>
/// <param name="LostToFractions">Value that truncation has removed so far, cumulative.</param>
/// <param name="Elected">Candidates deemed elected at the end of this stage, most votes first.</param>
public sealed record Stage(
    int Number,
    StageKind Kind,
    int? Subject,
    TieResolution Tie,
    int PapersMoved,
    ImmutableArray<VoteValue> Totals,
    VoteValue NonTransferable,
    VoteValue LostToFractions,
    ImmutableArray<int> Elected);

/// <summary>The full record of a count. <see cref="Pending"/> is set when it stopped at a lot.</summary>
public sealed record CountRecord(
    int Seats,
    int ValidPapers,
    int Quota,
    ImmutableArray<Stage> Stages,
    ImmutableArray<int> Elected,
    PendingLot? Pending)
{
    public bool IsComplete => Pending is null;
}
