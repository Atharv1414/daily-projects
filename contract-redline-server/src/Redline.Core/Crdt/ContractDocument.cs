using System.Security.Cryptography;
using System.Text;

namespace Redline.Core.Crdt;

public enum ApplyResult
{
    Applied,
    Duplicate,

    /// <summary>Kept until the operations it refers to arrive.</summary>
    Buffered,
}

/// <summary>A stretch of the redline with one state and, unless agreed, the change behind it.</summary>
public sealed record Segment(string Text, TextState State, OpId? ChangeId, string? ProposedBy, string? StruckBy);

/// <summary>
/// A contract as a sequence CRDT (Fugue) with tracked changes built into its state. Any two copies
/// that hold the same operations show the same redline, whatever order the operations arrived in.
/// Not thread-safe: the server gives each document one lock.
/// </summary>
public sealed class ContractDocument
{
    private readonly List<char> _text = [];
    private readonly Run _root = new() { Replica = -1, Start = 0, Offset = 0, Length = 0, Change = null };
    private readonly OrderIndex _order;
    private readonly Dictionary<int, List<Run>> _byReplica = [];
    private readonly Dictionary<OpId, Change> _changes = [];
    private readonly Dictionary<int, List<Op>> _waiting = [];

    public ContractDocument() => _order = new OrderIndex(_root);

    public VersionVector Version { get; } = new();

    /// <summary>Length of the redline: everything on screen, including struck text.</summary>
    public int Length => _order.VisibleLength;

    public int RunCount => _order.Count - 1;

    public int CharacterCount => _text.Count;

    public int BufferedCount => _waiting.Values.Sum(list => list.Count);

    // ---- Applying operations -------------------------------------------------------------------

    public ApplyResult Apply(Op op)
    {
        ArgumentNullException.ThrowIfNull(op);
        if (op.Span < 1)
        {
            throw new ArgumentException("An insert needs at least one character.", nameof(op));
        }

        if (Version.Contains(op.Id))
        {
            return ApplyResult.Duplicate;
        }

        if (FirstMissing(op) is { } missing)
        {
            if (!_waiting.TryGetValue(missing.Replica, out var queue))
            {
                _waiting[missing.Replica] = queue = [];
            }

            if (!queue.Exists(w => w.Id == op.Id))
            {
                queue.Add(op);
            }

            return ApplyResult.Buffered;
        }

        Integrate(op);
        ReleaseWaiting(op.Id.Replica);
        return ApplyResult.Applied;
    }

    /// <summary>The first id the operation needs that is not here yet, or null if it can be applied now.</summary>
    public OpId? FirstMissing(Op op)
    {
        ArgumentNullException.ThrowIfNull(op);
        foreach (var id in op.Dependencies())
        {
            if (!Version.Contains(id))
            {
                return id;
            }
        }

        return null;
    }

    private void ReleaseWaiting(int replica)
    {
        // Releasing one operation can release others, so keep a worklist instead of recursing.
        var replicas = new Queue<int>([replica]);
        while (replicas.TryDequeue(out var next))
        {
            if (!_waiting.Remove(next, out var queue))
            {
                continue;
            }

            foreach (var op in queue.OrderBy(o => o.Id))
            {
                if (Version.Contains(op.Id))
                {
                    continue;
                }

                if (FirstMissing(op) is { } missing)
                {
                    if (!_waiting.TryGetValue(missing.Replica, out var again))
                    {
                        _waiting[missing.Replica] = again = [];
                    }

                    again.Add(op);
                    continue;
                }

                Integrate(op);
                replicas.Enqueue(op.Id.Replica);
            }
        }
    }

    private void Integrate(Op op)
    {
        switch (op)
        {
            case InsertOp insert:
                IntegrateInsert(insert);
                break;
            case DeleteOp delete:
                IntegrateDelete(delete);
                break;
            case DecideOp decide:
                IntegrateDecision(decide);
                break;
            default:
                throw new ArgumentException($"Unknown operation {op.GetType().Name}.", nameof(op));
        }

        Version.Advance(op.Id.Replica, op.LastCounter);
    }

    private void IntegrateInsert(InsertOp op)
    {
        var change = op.ChangeId is { } id ? Track(id, op) : null;
        change?.Inserted.Add(new IdRange(op.Id.Replica, op.Id.Counter, op.LastCounter));

        var offset = _text.Count;
        _text.AddRange(op.Text);

        var parent = op.Parent is { } parentId ? Locate(parentId) : (Run: _root, Offset: -1);
        if (op.Side == Side.Right && CanExtend(parent.Run, parent.Offset, op, change, offset))
        {
            parent.Run.Length += op.Text.Length;
            OrderIndex.Refresh(parent.Run);
            return;
        }

        var run = new Run
        {
            Replica = op.Id.Replica,
            Start = op.Id.Counter,
            Offset = offset,
            Length = op.Text.Length,
            Change = change,
        };
        run.State = Derive(run);

        if (op.Side == Side.Right)
        {
            if (parent.Run != _root && parent.Offset < parent.Run.Length - 1)
            {
                Split(parent.Run, parent.Offset + 1);
            }

            AttachRight(parent.Run, run);
        }
        else
        {
            AttachLeft(parent.Offset > 0 ? Split(parent.Run, parent.Offset) : parent.Run, run);
        }

        Register(run);
    }

    /// <summary>Typing forwards extends the last run instead of adding a node per keystroke.</summary>
    private bool CanExtend(Run run, int offset, InsertOp op, Change? change, int textOffset) =>
        run != _root
        && run.Replica == op.Id.Replica
        && run.End + 1 == op.Id.Counter
        && offset == run.Length - 1
        && run.Rights.Count == 0
        && run.Change == change
        && run.Marks is null
        && (change is null || change.Decisions.Count == 0)
        && run.Offset + run.Length == textOffset;

    private void AttachRight(Run parent, Run run)
    {
        var at = SiblingIndex(parent.Rights, run.HeadId);
        _order.InsertAfter(at == 0 ? parent : LastOf(parent.Rights[at - 1]), run);
        parent.Rights.Insert(at, run);
    }

    private void AttachLeft(Run parent, Run run)
    {
        var at = SiblingIndex(parent.Lefts, run.HeadId);
        if (at > 0)
        {
            _order.InsertAfter(LastOf(parent.Lefts[at - 1]), run);
        }
        else
        {
            _order.InsertBefore(parent.Lefts.Count > 0 ? FirstOf(parent.Lefts[0]) : parent, run);
        }

        parent.Lefts.Insert(at, run);
    }

    private static int SiblingIndex(List<Run> siblings, OpId id)
    {
        var at = siblings.Count;
        while (at > 0 && siblings[at - 1].HeadId > id)
        {
            at--;
        }

        return at;
    }

    private static Run LastOf(Run run)
    {
        while (run.Rights.Count > 0)
        {
            run = run.Rights[^1];
        }

        return run;
    }

    private static Run FirstOf(Run run)
    {
        while (run.Lefts.Count > 0)
        {
            run = run.Lefts[0];
        }

        return run;
    }

    private void IntegrateDelete(DeleteOp op)
    {
        var change = Track(op.ChangeId, op);
        foreach (var target in op.Targets)
        {
            change.Deleted.Add(target);
            foreach (var run in Isolate(target))
            {
                // Copy on write: pieces of a split run share one list.
                run.Marks = [.. run.Marks ?? [], new DeleteMark(change, op.Id.Counter)];
                Restate(run);
            }
        }
    }

    private void IntegrateDecision(DecideOp op)
    {
        if (!_changes.TryGetValue(op.ChangeId, out var change))
        {
            throw new InvalidOperationException($"Operation {op.Id} decides unknown change {op.ChangeId}.");
        }

        change.Decide(op);

        // Keystrokes of one change share a run, so cut it where the reviewer's view ended.
        var unseen = op.Through + 1;
        if (change.Inserted.Exists(range => range.From <= unseen && unseen <= range.To))
        {
            SplitBefore(new OpId(op.ChangeId.Replica, unseen));
        }

        foreach (var run in change.Inserted.Concat(change.Deleted).SelectMany(Isolate))
        {
            Restate(run);
        }
    }

    private Change Track(OpId id, Op op)
    {
        if (!_changes.TryGetValue(id, out var change))
        {
            _changes[id] = change = new Change(id, op.Party);
        }

        change.Extend(op.LastCounter);
        return change;
    }

    // ---- Runs ----------------------------------------------------------------------------------

    private void Register(Run run)
    {
        if (!_byReplica.TryGetValue(run.Replica, out var runs))
        {
            _byReplica[run.Replica] = runs = [];
        }

        runs.Insert(IndexAtOrBefore(runs, run.Start) + 1, run);
    }

    private static int IndexAtOrBefore(List<Run> runs, long counter)
    {
        var (low, high) = (0, runs.Count - 1);
        while (low <= high)
        {
            var middle = (low + high) / 2;
            if (runs[middle].Start <= counter)
            {
                low = middle + 1;
            }
            else
            {
                high = middle - 1;
            }
        }

        return high;
    }

    private (Run Run, int Offset) Locate(OpId id)
    {
        if (_byReplica.TryGetValue(id.Replica, out var runs))
        {
            var at = IndexAtOrBefore(runs, id.Counter);
            if (at >= 0 && id.Counter <= runs[at].End)
            {
                return (runs[at], (int)(id.Counter - runs[at].Start));
            }
        }

        throw new InvalidOperationException($"{id} is not a character in this document.");
    }

    private Run Split(Run run, int at)
    {
        var tail = new Run
        {
            Replica = run.Replica,
            Start = run.Start + at,
            Offset = run.Offset + at,
            Length = run.Length - at,
            Change = run.Change,
            State = run.State,
            Marks = run.Marks,
        };
        run.Length = at;
        run.HandRightsTo(tail);
        OrderIndex.Refresh(run);
        _order.InsertAfter(run, tail);
        Register(tail);
        return tail;
    }

    private void SplitBefore(OpId id)
    {
        var (run, offset) = Locate(id);
        if (offset > 0)
        {
            Split(run, offset);
        }
    }

    /// <summary>The runs that cover exactly this range, splitting at its ends if needed.</summary>
    private List<Run> Isolate(IdRange range)
    {
        SplitBefore(new OpId(range.Replica, range.From));
        var (last, offset) = Locate(new OpId(range.Replica, range.To));
        if (offset < last.Length - 1)
        {
            Split(last, offset + 1);
        }

        var runs = _byReplica[range.Replica];
        var result = new List<Run>();
        for (var i = IndexAtOrBefore(runs, range.From); i < runs.Count && runs[i].Start <= range.To; i++)
        {
            result.Add(runs[i]);
        }

        return result;
    }

    private static void Restate(Run run)
    {
        var state = Derive(run);
        if (state != run.State)
        {
            run.State = state;
            OrderIndex.Refresh(run);
        }
    }

    /// <summary>
    /// State is a pure function of the operations held, never of their order. The rule that matters
    /// to lawyers: agreed text changes only when the other side accepts the change.
    /// </summary>
    private static TextState Derive(Run run)
    {
        var inserted = run.Change?.StatusAt(run.Start) ?? ChangeStatus.Accepted;
        if (inserted == ChangeStatus.Rejected)
        {
            return TextState.Gone;
        }

        var agreed = inserted == ChangeStatus.Accepted;
        var struck = false;
        foreach (var mark in run.Marks ?? [])
        {
            switch (mark.Change.StatusAt(mark.Counter))
            {
                case ChangeStatus.Accepted:
                    return TextState.Gone;
                case ChangeStatus.Rejected:
                    continue;
                default:
                    if (!agreed && mark.Change.Party == run.Change!.Party)
                    {
                        return TextState.Gone; // Withdrawn by its own side before it was agreed.
                    }

                    struck = true;
                    break;
            }
        }

        return (agreed, struck) switch
        {
            (true, false) => TextState.Agreed,
            (true, true) => TextState.Struck,
            (false, false) => TextState.Proposed,
            (false, true) => TextState.Contested,
        };
    }

    // ---- What an editor needs to turn positions into operations ----------------------------------

    /// <summary>Where new text typed at a position hangs in the Fugue tree.</summary>
    public (OpId? Parent, Side Side) AnchorAt(int position)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(position);
        ArgumentOutOfRangeException.ThrowIfGreaterThan(position, Length);
        var (run, offset) = position == 0 ? (_root, -1) : _order.Find(position - 1);
        if (run != _root && offset < run.Length - 1)
        {
            return (new OpId(run.Replica, run.Start + offset + 1), Side.Left);
        }

        if (run.Rights.Count > 0)
        {
            // The next character in document order, tombstones included, starts the right subtree.
            return (OrderIndex.Next(run)!.HeadId, Side.Left);
        }

        return (run == _root ? null : run.TailId, Side.Right);
    }

    /// <summary>Ids of the visible characters in a span that <paramref name="party"/> has not already struck.</summary>
    public IReadOnlyList<IdRange> RangesFor(int position, int length, string party)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(position);
        ArgumentOutOfRangeException.ThrowIfNegative(length);
        ArgumentOutOfRangeException.ThrowIfGreaterThan(position + length, Length);
        var ranges = new List<IdRange>();
        if (length == 0)
        {
            return ranges;
        }

        var (run, offset) = _order.Find(position);
        while (length > 0)
        {
            if (run.State != TextState.Gone)
            {
                var take = Math.Min(length, run.Length - offset);
                if (!StruckBy(run, party))
                {
                    var from = run.Start + offset;
                    if (ranges.Count > 0 && ranges[^1].Replica == run.Replica && ranges[^1].To + 1 == from)
                    {
                        ranges[^1] = ranges[^1] with { To = from + take - 1 };
                    }
                    else
                    {
                        ranges.Add(new IdRange(run.Replica, from, from + take - 1));
                    }
                }

                length -= take;
            }

            offset = 0;
            run = OrderIndex.Next(run) ?? _root;
        }

        return ranges;
    }

    private static bool StruckBy(Run run, string party) =>
        run.Marks?.Exists(m => m.Change.Party == party && IsOpen(m.Change.StatusAt(m.Counter))) ?? false;

    private static bool IsOpen(ChangeStatus status) => status is ChangeStatus.Pending or ChangeStatus.Disputed;

    public bool HasCharacter(OpId id) =>
        _byReplica.TryGetValue(id.Replica, out var runs)
        && IndexAtOrBefore(runs, id.Counter) is >= 0 and var at
        && id.Counter <= runs[at].End;

    /// <summary>False if any counter in the range belongs to a deletion or a decision.</summary>
    public bool IsAllText(IdRange range)
    {
        if (!_byReplica.ContainsKey(range.Replica))
        {
            return false;
        }

        long covered = 0;
        foreach (var run in RunsIn(range))
        {
            covered += Math.Max(0, Math.Min(run.End, range.To) - Math.Max(run.Start, range.From) + 1);
        }

        return covered == range.Length;
    }

    public char CharacterAt(OpId id)
    {
        var (run, offset) = Locate(id);
        return _text[run.Offset + offset];
    }

    /// <summary>Position of a character on screen, or of where it used to be.</summary>
    public int PositionOf(OpId id)
    {
        var (run, offset) = Locate(id);
        return OrderIndex.PositionOf(run) + (run.State == TextState.Gone ? 0 : offset);
    }

    // ---- Changes -------------------------------------------------------------------------------

    public IReadOnlyList<ChangeSummary> Changes() =>
        [.. _changes.Values.Select(Summarise).OrderBy(c => c.Position).ThenBy(c => c.Id)];

    public ChangeSummary? FindChange(OpId id) => _changes.TryGetValue(id, out var change) ? Summarise(change) : null;

    public string? PartyOf(OpId changeId) => _changes.GetValueOrDefault(changeId)?.Party;

    /// <summary>Status of the part of a change written at a counter.</summary>
    public ChangeStatus StatusAt(OpId changeId, long counter) => _changes[changeId].StatusAt(counter);

    /// <summary>The decisions a new decision about a change must supersede.</summary>
    public IReadOnlyList<OpId> DecisionsOn(OpId changeId) =>
        _changes.TryGetValue(changeId, out var change) ? [.. change.Decisions.Select(d => d.Id).Order()] : [];

    private ChangeSummary Summarise(Change change)
    {
        var position = int.MaxValue;
        string Collect(List<IdRange> ranges, bool skipWithdrawn)
        {
            var text = new StringBuilder();
            foreach (var run in ranges.SelectMany(RunsIn).DistinctBy(r => r.HeadId).OrderBy(OrderIndex.PositionOf))
            {
                position = Math.Min(position, OrderIndex.PositionOf(run));
                if (!skipWithdrawn || !IsWithdrawn(run))
                {
                    AppendText(text, run);
                }
            }

            return text.ToString();
        }

        var inserted = Collect(change.Inserted, skipWithdrawn: true);
        var deleted = Collect(change.Deleted.FindAll(d => !WasOwnProposal(d, change.Party)), skipWithdrawn: false);
        var status = change.Overall();
        if (status == ChangeStatus.Pending && inserted.Length == 0 && deleted.Length == 0)
        {
            status = ChangeStatus.Withdrawn;
        }

        return new ChangeSummary(
            change.Id, change.Party, status, inserted, deleted, position == int.MaxValue ? 0 : position, change.LastCounter);
    }

    /// <summary>Runs overlapping a range. Ranges recorded by a delete are already isolated.</summary>
    private IEnumerable<Run> RunsIn(IdRange range)
    {
        var runs = _byReplica[range.Replica];
        for (var i = Math.Max(0, IndexAtOrBefore(runs, range.From)); i < runs.Count && runs[i].Start <= range.To; i++)
        {
            yield return runs[i];
        }
    }

    private static bool IsWithdrawn(Run run) =>
        run.State == TextState.Gone
        && run.Change is { } change
        && IsOpen(change.StatusAt(run.Start));

    private bool WasOwnProposal(IdRange range, string party) =>
        RunsIn(range).All(r => r.Change is { } c && c.Party == party && c.StatusAt(r.Start) != ChangeStatus.Accepted);

    // ---- Views ---------------------------------------------------------------------------------

    /// <summary>The redline, with neighbouring runs of the same change joined up.</summary>
    public IReadOnlyList<Segment> Segments()
    {
        var segments = new List<Segment>();
        var text = new StringBuilder();
        (TextState State, OpId? Change, string? Proposed, string? Struck)? current = null;
        foreach (var run in Runs())
        {
            if (run.State == TextState.Gone)
            {
                continue;
            }

            var strike = run.State is TextState.Struck or TextState.Contested
                ? run.Marks!.FindAll(m => IsOpen(m.Change.StatusAt(m.Counter))).MinBy(m => m.Change.Id).Change
                : null;
            var change = run.State switch
            {
                TextState.Agreed => null,
                TextState.Struck => strike,
                _ => run.Change,
            };
            var proposedBy = run.State is TextState.Proposed or TextState.Contested ? run.Change!.Party : null;
            var key = (run.State, change?.Id, proposedBy, strike?.Party);
            if (current is { } open && open != key)
            {
                segments.Add(new Segment(text.ToString(), open.State, open.Change, open.Proposed, open.Struck));
                text.Clear();
            }

            current = key;
            AppendText(text, run);
        }

        if (current is { } last)
        {
            segments.Add(new Segment(text.ToString(), last.State, last.Change, last.Proposed, last.Struck));
        }

        return segments;
    }

    /// <summary>Only what both sides have agreed: undecided insertions are out, undecided deletions are still in.</summary>
    public string AgreedText() => Join(run => run.State is TextState.Agreed or TextState.Struck);

    /// <summary>How the contract would read if every open change were accepted.</summary>
    public string ProposedText() => Join(run => run.State is TextState.Agreed or TextState.Proposed);

    /// <summary>Everything on screen. Positions in the editing API refer to this text.</summary>
    public string ScreenText() => Join(run => run.State != TextState.Gone);

    /// <summary>
    /// A hash of every character id in order with its state. Two copies that match here agree on
    /// tombstones and tracked changes, not only on the visible words.
    /// </summary>
    public string Fingerprint()
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        Span<byte> buffer = stackalloc byte[17];
        foreach (var run in Runs())
        {
            for (var i = 0; i < run.Length; i++)
            {
                BitConverter.TryWriteBytes(buffer, run.Replica);
                BitConverter.TryWriteBytes(buffer[4..], run.Start + i);
                BitConverter.TryWriteBytes(buffer[12..], (int)_text[run.Offset + i]);
                buffer[16] = (byte)run.State;
                hash.AppendData(buffer);
            }
        }

        return Convert.ToHexStringLower(hash.GetHashAndReset());
    }

    private string Join(Func<Run, bool> include)
    {
        var text = new StringBuilder();
        foreach (var run in Runs())
        {
            if (include(run))
            {
                AppendText(text, run);
            }
        }

        return text.ToString();
    }

    private void AppendText(StringBuilder target, Run run) =>
        target.Append(System.Runtime.InteropServices.CollectionsMarshal.AsSpan(_text).Slice(run.Offset, run.Length));

    private IEnumerable<Run> Runs()
    {
        for (var run = OrderIndex.Next(_root); run is not null; run = OrderIndex.Next(run))
        {
            yield return run;
        }
    }
}
