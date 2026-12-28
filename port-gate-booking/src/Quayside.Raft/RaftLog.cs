namespace Quayside.Raft;

/// <summary>The log in memory: a snapshot, then every entry after it.</summary>
internal sealed class RaftLog
{
    private readonly List<LogEntry> _entries = [];

    public RaftLog(Snapshot? snapshot, IEnumerable<LogEntry> entries)
    {
        Snapshot = snapshot;
        _entries.AddRange(entries);
    }

    public Snapshot? Snapshot { get; private set; }

    public long SnapshotIndex => Snapshot?.Index ?? 0;

    public long LastIndex => SnapshotIndex + _entries.Count;

    public long LastTerm => TermAt(LastIndex)!.Value;

    /// <summary>The term of an entry, or null when it is missing or already folded into the snapshot.</summary>
    public long? TermAt(long index)
    {
        if (index == SnapshotIndex)
        {
            return Snapshot?.Term ?? 0;
        }

        return index > SnapshotIndex && index <= LastIndex ? _entries[Position(index)].Term : null;
    }

    public void Append(LogEntry entry)
    {
        if (entry.Index != LastIndex + 1)
        {
            throw new InvalidOperationException($"Entry {entry.Index} does not follow {LastIndex}.");
        }

        _entries.Add(entry);
    }

    public void CutFrom(long index) => _entries.RemoveRange(Position(index), (int)(LastIndex - index + 1));

    public IReadOnlyList<LogEntry> Slice(long from, long to)
    {
        long last = Math.Min(to, LastIndex);
        return from > last ? [] : _entries.GetRange(Position(from), (int)(last - from + 1));
    }

    /// <summary>The first entry of the term found at <paramref name="index"/>: a whole term is skipped per refusal.</summary>
    public long FirstOfTerm(long index)
    {
        long term = TermAt(index)!.Value;
        while (index > SnapshotIndex + 1 && TermAt(index - 1) == term)
        {
            index--;
        }

        return index;
    }

    /// <summary>Replaces the start of the log. Later entries stay only if they continue this snapshot.</summary>
    public void Fold(Snapshot snapshot)
    {
        if (TermAt(snapshot.Index) == snapshot.Term)
        {
            _entries.RemoveRange(0, (int)(snapshot.Index - SnapshotIndex));
        }
        else
        {
            _entries.Clear();
        }

        Snapshot = snapshot;
    }

    private int Position(long index) => (int)(index - SnapshotIndex - 1);
}
