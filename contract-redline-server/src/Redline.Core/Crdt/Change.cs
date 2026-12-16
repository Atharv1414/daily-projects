namespace Redline.Core.Crdt;

public enum ChangeStatus
{
    Pending,
    Accepted,
    Rejected,

    /// <summary>Two people decided differently without seeing each other's decision. Treated as undecided.</summary>
    Disputed,

    /// <summary>Decided up to a point, with later edits still waiting.</summary>
    PartlyDecided,

    /// <summary>Taken back by the side that proposed it before anyone agreed to it.</summary>
    Withdrawn,
}

/// <summary>
/// A tracked change: any mix of insertions and deletions that is accepted or rejected as one unit.
/// Its decisions form a multi-value register, so concurrent disagreement is kept and shown, not
/// settled by whichever clock was faster.
/// </summary>
internal sealed class Change(OpId id, string party)
{
    private readonly List<DecideOp> _decisions = [];

    public OpId Id { get; } = id;

    public string Party { get; } = party;

    public List<IdRange> Inserted { get; } = [];

    public List<IdRange> Deleted { get; } = [];

    public long LastCounter { get; private set; } = id.Counter;

    public IReadOnlyList<DecideOp> Decisions => _decisions;

    public void Extend(long counter) => LastCounter = Math.Max(LastCounter, counter);

    public void Decide(DecideOp decision) => _decisions.Add(decision);

    /// <summary>The decisions in force for the part of the change written at <paramref name="counter"/>.</summary>
    public List<DecideOp> Heads(long counter)
    {
        var covering = _decisions.FindAll(d => d.Through >= counter);
        return covering.FindAll(d => !covering.Exists(other => other.Supersedes.Contains(d.Id)));
    }

    public ChangeStatus StatusAt(long counter)
    {
        if (_decisions.Count == 0)
        {
            return ChangeStatus.Pending;
        }

        var heads = Heads(counter);
        if (heads.Count == 0)
        {
            return ChangeStatus.Pending;
        }

        return heads.TrueForAll(h => h.Verdict == heads[0].Verdict)
            ? heads[0].Verdict == Verdict.Accept ? ChangeStatus.Accepted : ChangeStatus.Rejected
            : ChangeStatus.Disputed;
    }

    public ChangeStatus Overall()
    {
        var first = StatusAt(Id.Counter);
        return first == StatusAt(LastCounter) ? first : ChangeStatus.PartlyDecided;
    }
}

/// <summary>A change as shown in the review pane.</summary>
public sealed record ChangeSummary(
    OpId Id, string Party, ChangeStatus Status, string Inserted, string Deleted, int Position, long LastCounter);
