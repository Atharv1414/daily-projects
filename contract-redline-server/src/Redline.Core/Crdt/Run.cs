namespace Redline.Core.Crdt;

/// <summary>What a reader of the redline sees for a piece of text.</summary>
public enum TextState
{
    /// <summary>Agreed by both sides (or part of the original draft).</summary>
    Agreed,

    /// <summary>Inserted by one side, waiting for the other.</summary>
    Proposed,

    /// <summary>Agreed text that one side wants to delete.</summary>
    Struck,

    /// <summary>Proposed by one side and struck by the other while still undecided.</summary>
    Contested,

    /// <summary>Not visible: rejected, withdrawn, or deleted by agreement. Kept as a tombstone.</summary>
    Gone,
}

internal readonly record struct DeleteMark(Change Change, long Counter);

/// <summary>
/// A run of consecutive characters typed by one replica that share a state. Runs are nodes of two
/// trees at once: the Fugue tree that defines the order, and a treap that indexes that order by position.
/// </summary>
internal sealed class Run
{
    public required int Replica { get; init; }

    public required long Start { get; init; }

    public required int Offset { get; init; }

    public required int Length { get; set; }

    public required Change? Change { get; init; }

    public TextState State { get; set; }

    public List<DeleteMark>? Marks { get; set; }

    // Fugue tree. Left children hang from the first character and right children from the last:
    // a run is split before anything is attached to its middle.
    public List<Run> Lefts { get; private set; } = [];

    public List<Run> Rights { get; private set; } = [];

    // Treap over document order.
    public Run? TreeLeft { get; set; }

    public Run? TreeRight { get; set; }

    public Run? TreeParent { get; set; }

    public uint Priority { get; set; }

    public int VisibleSum { get; set; }

    public long End => Start + Length - 1;

    public OpId HeadId => new(Replica, Start);

    public OpId TailId => new(Replica, End);

    public int VisibleLength => State == TextState.Gone ? 0 : Length;

    public void HandRightsTo(Run tail)
    {
        (tail.Rights, Rights) = (Rights, [tail]);
    }
}
