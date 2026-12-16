namespace Redline.Core.Crdt;

/// <summary>
/// One person's editor: a local copy of the contract that keeps working offline and queues what it
/// did in <see cref="Outbox"/>. Edits are addressed by position on screen.
/// </summary>
public sealed class DraftSession
{
    private readonly List<Op> _outbox = [];
    private OpId? _openChange;
    private int _caret = -1;

    public DraftSession(int replica, string party, IEnumerable<Op>? history = null)
    {
        ArgumentOutOfRangeException.ThrowIfLessThan(replica, 1);
        ArgumentException.ThrowIfNullOrWhiteSpace(party);
        (Replica, Party) = (replica, party);
        Receive(history ?? []);
    }

    public int Replica { get; }

    public string Party { get; }

    public ContractDocument Document { get; } = new();

    /// <summary>Operations the server has not confirmed yet, oldest first.</summary>
    public IReadOnlyList<Op> Outbox => _outbox;

    public void Receive(IEnumerable<Op> ops)
    {
        ArgumentNullException.ThrowIfNull(ops);
        foreach (var op in ops)
        {
            Document.Apply(op);
        }
    }

    /// <summary>Drops everything the server has stored, up to and including a counter.</summary>
    public void Confirm(long throughCounter) => _outbox.RemoveAll(op => op.LastCounter <= throughCounter);

    /// <summary>The next edit starts a new change, even if it carries on from the last one.</summary>
    public void EndChange() => _openChange = null;

    /// <summary>Puts the cursor back into one of this session's undecided changes, so the next words join it.</summary>
    public void Reopen(OpId changeId, int position)
    {
        if (changeId.Replica != Replica || Document.FindChange(changeId) is null)
        {
            throw new ArgumentException($"{changeId} is not a change made in this session.", nameof(changeId));
        }

        (_openChange, _caret) = (changeId, position);
    }

    /// <summary>Types text. Carrying on from the last keystroke stays in the same change.</summary>
    public OpId Insert(int position, string text)
    {
        CheckText(text);
        if (position != _caret || (_openChange is { } open && Document.DecisionsOn(open).Count > 0))
        {
            EndChange();
        }

        // Anchor before allocating: a split surrogate pair has to fail without side effects.
        RejectInsidePair(position);
        var (parent, side) = Document.AnchorAt(position);
        var id = NextId();
        var change = _openChange ?? id;
        Commit(new InsertOp(id, Party, change, parent, side, text));
        _openChange = change;
        _caret = position + text.Length;
        return change;
    }

    /// <summary>Strikes text out. Returns null if this side had already struck all of it.</summary>
    public OpId? Delete(int position, int length)
    {
        EndChange();
        return DeleteWithin(position, length);
    }

    /// <summary>Replaces text as one change, so it cannot be half accepted.</summary>
    public OpId Replace(int position, int length, string text)
    {
        CheckText(text);
        EndChange();
        var before = Document.Length;
        _openChange = DeleteWithin(position, length);

        // The new words go after the struck ones, as in a paper mark-up. Text of ours that was still
        // only proposed has vanished from the screen, so measure from what is left.
        _caret = position + length - (before - Document.Length);
        return Insert(_caret, text);
    }

    public OpId Accept(OpId changeId) => Decide(changeId, Verdict.Accept);

    public OpId Reject(OpId changeId) => Decide(changeId, Verdict.Reject);

    private OpId? DeleteWithin(int position, int length)
    {
        RejectInsidePair(position);
        RejectInsidePair(position + length);
        var targets = Document.RangesFor(position, length, Party);
        _caret = -1;
        if (targets.Count == 0)
        {
            return null;
        }

        var id = NextId();
        Commit(new DeleteOp(id, Party, _openChange ?? id, targets));
        return id;
    }

    private OpId Decide(OpId changeId, Verdict verdict)
    {
        var change = Document.FindChange(changeId)
            ?? throw new ArgumentException($"There is no change {changeId}.", nameof(changeId));
        var id = NextId();
        Commit(new DecideOp(id, Party, changeId, change.LastCounter, verdict, Document.DecisionsOn(changeId)));
        return id;
    }

    private OpId NextId() => new(Replica, Document.Version[Replica] + 1);

    private void Commit(Op op)
    {
        if (Document.Apply(op) != ApplyResult.Applied)
        {
            throw new InvalidOperationException($"Local operation {op.Id} could not be applied.");
        }

        _outbox.Add(op);
    }

    private static void CheckText(string text)
    {
        ArgumentException.ThrowIfNullOrEmpty(text);
        if (!TextRules.IsWellFormed(text))
        {
            throw new ArgumentException("The text contains half of a surrogate pair.", nameof(text));
        }
    }

    private void RejectInsidePair(int position)
    {
        if (position <= 0 || position >= Document.Length)
        {
            return;
        }

        var before = Document.RangesFor(position - 1, 1, string.Empty)[0];
        if (char.IsHighSurrogate(Document.CharacterAt(new OpId(before.Replica, before.From))))
        {
            throw new ArgumentException($"Position {position} is inside a character.", nameof(position));
        }
    }
}

public static class TextRules
{
    /// <summary>True if every surrogate in the text has its partner.</summary>
    public static bool IsWellFormed(string text)
    {
        ArgumentNullException.ThrowIfNull(text);
        for (var i = 0; i < text.Length; i++)
        {
            if (char.IsHighSurrogate(text[i]) && i + 1 < text.Length && char.IsLowSurrogate(text[i + 1]))
            {
                i++;
            }
            else if (char.IsSurrogate(text[i]))
            {
                return false;
            }
        }

        return true;
    }
}
