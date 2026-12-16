using System.Text.Json.Serialization;

namespace Redline.Core.Crdt;

/// <summary>Which side of its parent a run hangs from in the Fugue tree.</summary>
public enum Side
{
    Left,
    Right,
}

public enum Verdict
{
    Accept,
    Reject,
}

/// <summary>
/// One immutable operation. Operations from different replicas commute; operations that refer to
/// each other wait until what they refer to has arrived (see <see cref="Dependencies"/>).
/// </summary>
[JsonPolymorphic(TypeDiscriminatorPropertyName = "op")]
[JsonDerivedType(typeof(InsertOp), "ins")]
[JsonDerivedType(typeof(DeleteOp), "del")]
[JsonDerivedType(typeof(DecideOp), "dec")]
public abstract record Op(OpId Id, string Party)
{
    /// <summary>How many counters the operation uses: one per character for an insert, otherwise one.</summary>
    [JsonIgnore]
    public virtual int Span => 1;

    [JsonIgnore]
    public long LastCounter => Id.Counter + Span - 1;

    /// <summary>Ids that must already be present before this operation can be applied.</summary>
    public abstract IEnumerable<OpId> Dependencies();

    protected IEnumerable<OpId> OwnPredecessor()
    {
        if (Id.Counter > 1)
        {
            yield return new OpId(Id.Replica, Id.Counter - 1);
        }
    }
}

/// <summary>
/// Inserts a run of text. The first character hangs from <paramref name="Parent"/> (null = the start
/// of the document) and each later character is the right child of the one before it.
/// A null <paramref name="ChangeId"/> means the original draft, which nobody has to accept.
/// </summary>
public sealed record InsertOp(OpId Id, string Party, OpId? ChangeId, OpId? Parent, Side Side, string Text)
    : Op(Id, Party)
{
    [JsonIgnore]
    public override int Span => Text.Length;

    public override IEnumerable<OpId> Dependencies()
    {
        foreach (var id in OwnPredecessor())
        {
            yield return id;
        }

        if (Parent is { } parent)
        {
            yield return parent;
        }
    }
}

/// <summary>Proposes to delete some characters. Nothing disappears until the other side agrees.</summary>
public sealed record DeleteOp(OpId Id, string Party, OpId ChangeId, IReadOnlyList<IdRange> Targets) : Op(Id, Party)
{
    public override IEnumerable<OpId> Dependencies() =>
        OwnPredecessor().Concat(Targets.Select(t => new OpId(t.Replica, t.To)));
}

/// <summary>
/// Accepts or rejects a change, but only the part up to <paramref name="Through"/>: the last counter
/// of the change that the person deciding had on screen. Text typed into the same change later, or
/// concurrently, is not covered. <paramref name="Supersedes"/> lists the earlier decisions they saw.
/// </summary>
public sealed record DecideOp(
    OpId Id, string Party, OpId ChangeId, long Through, Verdict Verdict, IReadOnlyList<OpId> Supersedes)
    : Op(Id, Party)
{
    public override IEnumerable<OpId> Dependencies() =>
        OwnPredecessor().Append(new OpId(ChangeId.Replica, Through)).Concat(Supersedes);
}
