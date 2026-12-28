using System.Text.Json.Serialization;

namespace Quayside.Raft;

/// <summary>One line of the replicated log. Empty data is a marker a new leader writes.</summary>
public sealed record LogEntry(long Index, long Term, byte[] Data);

/// <summary>What a server must remember to be honest about its votes.</summary>
public sealed record HardState(long Term, int? VotedFor)
{
    public static readonly HardState Initial = new(0, null);
}

/// <summary>Everything up to and including <see cref="Index"/>, folded into one blob.</summary>
public sealed record Snapshot(long Index, long Term, byte[] State);

[JsonPolymorphic(TypeDiscriminatorPropertyName = "kind")]
[JsonDerivedType(typeof(VoteRequest), "vote")]
[JsonDerivedType(typeof(VoteResponse), "voted")]
[JsonDerivedType(typeof(AppendRequest), "append")]
[JsonDerivedType(typeof(AppendResponse), "appended")]
[JsonDerivedType(typeof(SnapshotRequest), "snapshot")]
[JsonDerivedType(typeof(TakeOver), "takeover")]
public abstract record Message(long Term);

/// <summary>A trial vote asks "would you vote for me?" without disturbing anybody's term.</summary>
public sealed record VoteRequest(long Term, long LastIndex, long LastTerm, bool Trial) : Message(Term);

public sealed record VoteResponse(long Term, bool Granted, bool Trial) : Message(Term);

/// <summary><see cref="Round"/> numbers the heartbeats, so an answer proves when the follower still agreed.</summary>
public sealed record AppendRequest(
    long Term, long PreviousIndex, long PreviousTerm, IReadOnlyList<LogEntry> Entries, long Commit, long Round) : Message(Term);

/// <summary>On success <see cref="Index"/> is the last entry known to match. On failure it is where to try next.</summary>
public sealed record AppendResponse(long Term, bool Success, long Index, long Round) : Message(Term);

public sealed record SnapshotRequest(long Term, Snapshot Snapshot, long Round) : Message(Term);

/// <summary>Sent by a leader that is about to be switched off: "stand for election now".</summary>
public sealed record TakeOver(long Term) : Message(Term);

public readonly record struct Envelope(int From, int To, Message Message);

public enum Role
{
    Follower,
    TrialCandidate,
    Candidate,
    Leader,
}

/// <summary>Timings, counted in ticks so that nothing in this library reads a clock.</summary>
public sealed record RaftOptions
{
    public int HeartbeatTicks { get; init; } = 3;

    /// <summary>A follower waits between one and two times this long before standing for election.</summary>
    public int ElectionTicks { get; init; } = 15;

    public int MaxEntriesPerMessage { get; init; } = 256;
}

/// <summary>Mistakes that can be switched on to check that the simulator notices them.</summary>
public enum PlantedBug
{
    None,
    CommitsOldTermsByCounting,
    VotesForShorterLogs,
    ReadsWithoutAsking,
    CutsLogOnEveryAppend,
    AnswersBeforeSaving,
    ForgetsItsVote,
    IgnoresRepeatedRequests,
    SnapshotLosesRequestKeys,
}
