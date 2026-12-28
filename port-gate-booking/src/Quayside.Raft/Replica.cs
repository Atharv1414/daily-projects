namespace Quayside.Raft;

/// <summary>The thing being copied. Given the same commands in the same order, every copy must end up the same.</summary>
public interface IStateMachine
{
    byte[] Apply(byte[] command);

    byte[] Save();

    void Load(byte[] state);
}

public enum Verdict
{
    /// <summary>Done, and a majority has it on disk.</summary>
    Done,

    /// <summary>This server is not the leader. Nothing happened, so ask another one.</summary>
    NotLeader,

    /// <summary>Leadership moved while the command was on its way. It may still happen.</summary>
    Unknown,
}

public readonly record struct Reply(Verdict Verdict, byte[]? Result);

/// <summary>
/// One server: the algorithm, its disk and its copy of the data. Both the real service and the
/// simulator run this class, so they share the order "save, send, apply, answer".
/// Not thread-safe. The host calls it from one loop.
/// </summary>
public sealed class Replica
{
    private readonly RaftNode _node;
    private readonly RaftStore _store;
    private readonly IStateMachine _machine;
    private readonly Action<Envelope> _send;
    private readonly int _snapshotEvery;
    private readonly PlantedBug _bug;
    private readonly SortedDictionary<long, Waiting> _writes = [];
    private readonly Dictionary<long, Action<bool>> _reads = [];
    private long _nextRead;

    public Replica(
        int id,
        IReadOnlyList<int> members,
        RaftOptions options,
        IDisk disk,
        IStateMachine machine,
        Action<Envelope> send,
        Random random,
        int snapshotEvery = 10_000)
        : this(id, members, options, disk, machine, send, random, snapshotEvery, PlantedBug.None)
    {
    }

    internal Replica(
        int id,
        IReadOnlyList<int> members,
        RaftOptions options,
        IDisk disk,
        IStateMachine machine,
        Action<Envelope> send,
        Random random,
        int snapshotEvery,
        PlantedBug bug)
    {
        ArgumentNullException.ThrowIfNull(machine);
        _store = new RaftStore(disk);
        _machine = machine;
        _send = send;
        _snapshotEvery = snapshotEvery;
        _bug = bug;
        SavedState saved = _store.Load();
        if (saved.Snapshot is not null)
        {
            _machine.Load(saved.Snapshot.State);
        }

        _node = new RaftNode(id, members, options, saved, random) { Bug = bug };
        Applied = _node.SnapshotIndex;
    }

    /// <summary>Raised for every entry as it is applied.</summary>
    public event Action<LogEntry>? EntryApplied;

    public RaftNode Node => _node;

    public long Applied { get; private set; }

    public void Tick() => _node.Tick();

    public void Receive(int from, Message message) => _node.Receive(from, message);

    public void Write(byte[] command, Action<Reply> answer)
    {
        ArgumentNullException.ThrowIfNull(answer);
        if (_node.Propose(command) is { } index)
        {
            _writes[index] = new Waiting(_node.Term, answer);
        }
        else
        {
            answer(new Reply(Verdict.NotLeader, null));
        }
    }

    /// <summary>Calls back with true once the local copy is safe to read, and false if this is not the leader.</summary>
    public void Read(Action<bool> ready)
    {
        ArgumentNullException.ThrowIfNull(ready);
        long id = ++_nextRead;
        if (_node.RequestRead(id))
        {
            _reads[id] = ready;
        }
        else
        {
            ready(false);
        }
    }

    /// <summary>Carries out the work the algorithm asked for. Call it after one step, or after a batch of them.</summary>
    public void Flush()
    {
        Ready ready = _node.TakeReady();
        if (_bug == PlantedBug.AnswersBeforeSaving)
        {
            Send(ready);
            Save(ready);
        }
        else
        {
            Save(ready);
            Send(ready);
        }

        foreach (LogEntry entry in ready.Committed)
        {
            Apply(entry);
        }

        foreach (ReadOutcome read in ready.Reads)
        {
            if (_reads.Remove(read.Id, out Action<bool>? answer))
            {
                answer(read.Confirmed);
            }
        }

        if (Applied - _node.SnapshotIndex >= _snapshotEvery)
        {
            Fold();
        }
    }

    private void Save(Ready ready)
    {
        HardState? hard = ready.HardState;
        if (hard is not null && _bug == PlantedBug.ForgetsItsVote)
        {
            hard = hard with { VotedFor = null };
        }

        if (ready.Snapshot is { } snapshot)
        {
            _store.Save(hard, []);
            _store.SaveSnapshot(snapshot, _node.EntriesAfterSnapshot());
            _machine.Load(snapshot.State);
            Applied = snapshot.Index;
            Settle(snapshot.Index);
            return;
        }

        _store.Save(hard, ready.Entries);
    }

    private void Send(Ready ready)
    {
        foreach (Envelope envelope in ready.Messages)
        {
            _send(envelope);
        }
    }

    private void Apply(LogEntry entry)
    {
        byte[]? result = entry.Data.Length == 0 ? null : _machine.Apply(entry.Data);
        Applied = entry.Index;
        EntryApplied?.Invoke(entry);
        if (_writes.Remove(entry.Index, out Waiting waiting))
        {
            // Same place in the log but another term means our command was replaced by somebody else's.
            waiting.Answer(waiting.Term == entry.Term ? new Reply(Verdict.Done, result) : new Reply(Verdict.NotLeader, null));
        }
    }

    /// <summary>A snapshot jumped over these entries, so nobody here saw how they ended.</summary>
    private void Settle(long upTo)
    {
        while (_writes.Count > 0 && _writes.First() is var (index, waiting) && index <= upTo)
        {
            _writes.Remove(index);
            waiting.Answer(new Reply(Verdict.Unknown, null));
        }
    }

    private void Fold()
    {
        long term = _node.TermAt(Applied)!.Value;
        var snapshot = new Snapshot(Applied, term, _machine.Save());
        _node.Compact(snapshot);
        _store.SaveSnapshot(snapshot, _node.EntriesAfterSnapshot());
    }

    private readonly record struct Waiting(long Term, Action<Reply> Answer);
}
