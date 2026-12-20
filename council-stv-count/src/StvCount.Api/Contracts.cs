using System.Collections.Immutable;
using StvCount.Application;
using StvCount.Domain;

namespace StvCount.Api;

public sealed record CandidateRequest(string Name, string? Party);

public sealed record ContestRequest(string Council, string Ward, int Seats, int VerifiedPapers, ImmutableArray<CandidateRequest> Candidates)
{
    public NewContest ToDomain() => new(
        Council ?? string.Empty, Ward ?? string.Empty, Seats, VerifiedPapers,
        Candidates.IsDefault ? [] : [.. Candidates.Select((c, i) => new Candidate(i, c.Name, c.Party ?? "Independent"))]);
}

public sealed record LotRequest(string Candidate);

/// <summary>A ruling by candidate name, so that nobody has to count boxes.</summary>
public sealed record RulingRequest(ImmutableArray<string>? Preferences, RejectionGround? RejectOn)
{
    public Ruling ToDomain(Contest contest) => new(
        Preferences is { } names ? [.. names.Select(n => Names.Position(contest, n))] : null, RejectOn);
}

public sealed record StageResponse(
    int Stage, StageKind Kind, string? Candidate, TieResolution Tie, int PapersMoved,
    IReadOnlyDictionary<string, string> Votes, string NonTransferable, string LostToFractions, IReadOnlyList<string> Elected);

public sealed record PendingLotResponse(int Stage, LotPurpose Purpose, IReadOnlyList<string> Between);

public sealed record CountResponse(
    int Run, bool Complete, int ValidPapers, int Quota, IReadOnlyList<string> Elected,
    PendingLotResponse? DrawLotBetween, IReadOnlyList<StageResponse> Stages, string PapersSha256)
{
    public static CountResponse From(Contest contest, CountRun run)
    {
        ArgumentNullException.ThrowIfNull(contest);
        ArgumentNullException.ThrowIfNull(run);
        var record = run.Record;
        string Name(int position) => contest.Candidates[position].Name;
        return new(
            run.RunNumber, record.IsComplete, record.ValidPapers, record.Quota, [.. record.Elected.Select(Name)],
            record.Pending is { } p ? new(p.Stage, p.Purpose, [.. p.Tied.Select(Name)]) : null,
            [.. record.Stages.Select(s => new StageResponse(
                s.Number, s.Kind, s.Subject is { } c ? Name(c) : null, s.Tie, s.PapersMoved,
                contest.Candidates.ToDictionary(x => x.Name, x => s.Totals[x.Position].ToString()),
                s.NonTransferable.ToString(), s.LostToFractions.ToString(), [.. s.Elected.Select(Name)]))],
            run.Fingerprint);
    }
}

public sealed record ResultResponse(string Council, string Ward, int Seats, CountResponse Count, IReadOnlyDictionary<RejectionGround, int> RejectedPapers);

public sealed record AuditResponse(bool ChainIntact, long? FirstBrokenEntry, IReadOnlyList<AuditEntry> Entries);

internal static class Names
{
    public static int Position(Contest contest, string name) =>
        contest.Candidates.FirstOrDefault(c => string.Equals(c.Name, name, StringComparison.OrdinalIgnoreCase))?.Position
        ?? throw new CountingException(ErrorKind.Invalid, $"'{name}' is not a candidate in {contest.Ward}.");
}
