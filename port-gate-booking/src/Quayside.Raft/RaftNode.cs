namespace Quayside.Raft;

/// <summary>
/// Work for the host after a step. The order matters: save, then send, then apply.
/// </summary>
public sealed record Ready(
    HardState? HardState,
    Snapshot? Snapshot,
    IReadOnlyList<LogEntry> Entries,
    IReadOnlyList<Envelope> Messages,
    IReadOnlyList<LogEntry> Committed,
    IReadOnlyList<ReadOutcome> Reads);

public readonly record struct ReadOutcome(long Id, bool Confirmed);

/// <summary>
/// The Raft algorithm as a plain object: no threads, clock, disk or network. The same inputs always
/// give the same outputs, which is what lets the simulator replay a failure from its seed.
/// </summary>
public sealed class RaftNode
{
    private readonly RaftOptions _options;
    private readonly Random _random;
    private readonly RaftLog _log;
    private readonly int[] _peers;
    private readonly Dictionary<int, Progress> _progress = [];
    private readonly HashSet<int> _votes = [];
    private readonly List<PendingRead> _reads = [];
    private readonly List<ReadOutcome> _readOutcomes = [];
    private readonly List<Envelope> _outbox = [];

    private HardState _hard;
    private bool _hardChanged;
    private long _firstUnsaved;
    private Snapshot? _received;
    private long _handedOver;
    private int _elapsed;
    private int _timeout;
    private int _sinceQuorum;
    private long _round;
    private int? _successor;
    private int _successorElapsed;

    public RaftNode(int id, IReadOnlyList<int> members, RaftOptions options, SavedState saved, Random random)
    {
        ArgumentNullException.ThrowIfNull(members);
        ArgumentNullException.ThrowIfNull(saved);
        if (!members.Contains(id))
        {
            throw new ArgumentException($"Server {id} is not in the member list.", nameof(members));
        }

        Id = id;
        _peers = [.. members.Where(m => m != id)];
        _options = options;
        _random = random;
        _hard = saved.HardState;
        _log = new RaftLog(saved.Snapshot, saved.Entries);
        Commit = _handedOver = _log.SnapshotIndex;
        _firstUnsaved = _log.LastIndex + 1;
        RestartElectionTimer();
    }

    public int Id { get; }

    public Role Role { get; private set; }

    public long Term => _hard.Term;

    public int? Leader { get; private set; }

    public long Commit { get; private set; }

    public long LastIndex => _log.LastIndex;

    public long SnapshotIndex => _log.SnapshotIndex;

    public bool IsTransferring => _successor is not null;

    internal PlantedBug Bug { get; init; }

    private int Quorum => ((_peers.Length + 1) / 2) + 1;

    /// <summary>The term of an entry this server still holds. The simulator uses it to compare logs.</summary>
    public long? TermAt(long index) => _log.TermAt(index);

    public IReadOnlyList<LogEntry> EntriesAfterSnapshot() => _log.Slice(_log.SnapshotIndex + 1, _log.LastIndex);

    public void Tick()
    {
        _elapsed++;
        if (Role != Role.Leader)
        {
            if (_elapsed >= _timeout)
            {
                Campaign(trial: true);
            }

            return;
        }

        if (_elapsed >= _options.HeartbeatTicks)
        {
            _elapsed = 0;
            _round++;
            Broadcast();
        }

        if (_successor is not null && ++_successorElapsed >= _options.ElectionTicks)
        {
            _successor = null;
        }

        if (++_sinceQuorum >= _options.ElectionTicks)
        {
            // A leader that cannot reach a majority must stop answering, not hope for the best.
            _sinceQuorum = 0;
            int heard = 1 + _progress.Values.Count(p => p.Heard);
            foreach (Progress progress in _progress.Values)
            {
                progress.Heard = false;
            }

            if (heard < Quorum)
            {
                BecomeFollower(Term, null);
            }
        }
    }

    /// <summary>Adds a command to the log. Returns its index, or null if this server is not taking commands.</summary>
    public long? Propose(byte[] data)
    {
        ArgumentNullException.ThrowIfNull(data);
        if (Role != Role.Leader || _successor is not null)
        {
            return null;
        }

        AppendOwn(data);
        Broadcast();
        AdvanceCommit();
        return _log.LastIndex;
    }

    /// <summary>
    /// Starts a read that must reflect every write finished before it. The leader proves it is still
    /// the leader by hearing from a majority, which costs a message round but no disk write.
    /// </summary>
    public bool RequestRead(long id)
    {
        if (Role != Role.Leader)
        {
            return false;
        }

        if (Bug == PlantedBug.ReadsWithoutAsking)
        {
            _readOutcomes.Add(new ReadOutcome(id, true));
            return true;
        }

        if (_log.TermAt(Commit) != Term)
        {
            return false; // A new leader does not know what is committed until its own marker is.
        }

        _round++;
        _reads.Add(new PendingRead(id, _round));
        Broadcast();
        ConfirmReads();
        return true;
    }

    /// <summary>Hands leadership to another server before a planned restart.</summary>
    public bool TransferTo(int successor)
    {
        if (Role != Role.Leader || !_progress.TryGetValue(successor, out Progress? progress))
        {
            return false;
        }

        _successor = successor;
        _successorElapsed = 0;
        if (progress.Match == _log.LastIndex)
        {
            Send(successor, new TakeOver(Term));
        }

        return true;
    }

    /// <summary>Called by the host after it has folded applied entries into a snapshot.</summary>
    public void Compact(Snapshot snapshot)
    {
        ArgumentNullException.ThrowIfNull(snapshot);
        if (snapshot.Index > _handedOver || snapshot.Index <= _log.SnapshotIndex)
        {
            throw new InvalidOperationException($"Cannot take a snapshot at {snapshot.Index}.");
        }

        _log.Fold(snapshot);
    }

    public void Receive(int from, Message message)
    {
        ArgumentNullException.ThrowIfNull(message);
        if (!_peers.Contains(from))
        {
            return;
        }

        if (message.Term > Term && message is not (VoteRequest { Trial: true } or VoteResponse { Trial: true, Granted: true }))
        {
            BecomeFollower(message.Term, message is AppendRequest or SnapshotRequest ? from : null);
        }
        else if (message.Term < Term)
        {
            // The sender is behind. Tell it so, unless it was only answering.
            switch (message)
            {
                case VoteRequest vote:
                    Send(from, new VoteResponse(Term, false, vote.Trial));
                    break;
                case AppendRequest or SnapshotRequest:
                    Send(from, new AppendResponse(Term, false, 0, 0));
                    break;
            }

            return;
        }

        switch (message)
        {
            case VoteRequest m:
                OnVoteRequest(from, m);
                break;
            case VoteResponse m:
                OnVoteResponse(from, m);
                break;
            case AppendRequest m:
                OnAppend(from, m);
                break;
            case AppendResponse m:
                OnAppendResponse(from, m);
                break;
            case SnapshotRequest m:
                OnSnapshot(from, m);
                break;
            case TakeOver when Role != Role.Leader:
                Campaign(trial: false);
                break;
        }
    }

    /// <summary>Collects the work created since the last call.</summary>
    public Ready TakeReady()
    {
        IReadOnlyList<LogEntry> committed = _log.Slice(_handedOver + 1, Commit);
        var ready = new Ready(
            _hardChanged ? _hard : null,
            _received,
            _log.Slice(Math.Max(_firstUnsaved, _log.SnapshotIndex + 1), _log.LastIndex),
            [.. _outbox],
            committed,
            [.. _readOutcomes]);
        _hardChanged = false;
        _received = null;
        _firstUnsaved = _log.LastIndex + 1;
        _handedOver = Commit;
        _outbox.Clear();
        _readOutcomes.Clear();
        return ready;
    }

    private void Campaign(bool trial)
    {
        RestartElectionTimer();
        Leader = null;
        _votes.Clear();
        _votes.Add(Id);
        Role = trial ? Role.TrialCandidate : Role.Candidate;
        if (!trial)
        {
            SetHard(new HardState(Term + 1, Id));
        }

        if (_votes.Count >= Quorum)
        {
            WinRound(trial);
            return;
        }

        long term = trial ? Term + 1 : Term;
        foreach (int peer in _peers)
        {
            Send(peer, new VoteRequest(term, _log.LastIndex, _log.LastTerm, trial));
        }
    }

    private void OnVoteRequest(int from, VoteRequest m)
    {
        bool upToDate = m.LastTerm > _log.LastTerm || (m.LastTerm == _log.LastTerm && m.LastIndex >= _log.LastIndex)
            || Bug == PlantedBug.VotesForShorterLogs;
        if (m.Trial)
        {
            // While a leader is around, nobody helps to unseat it. This stops a server with a bad cable
            // from forcing an election every time it reconnects.
            bool leaderAlive = Role == Role.Leader || (Leader is not null && _elapsed < _options.ElectionTicks);
            bool granted = upToDate && !leaderAlive && m.Term > Term;
            Send(from, new VoteResponse(granted ? m.Term : Term, granted, true));
            return;
        }

        bool free = _hard.VotedFor is null || _hard.VotedFor == from;
        if (free && upToDate && Role is not Role.Leader)
        {
            SetHard(_hard with { VotedFor = from });
            RestartElectionTimer();
            Send(from, new VoteResponse(Term, true, false));
        }
        else
        {
            Send(from, new VoteResponse(Term, false, false));
        }
    }

    private void OnVoteResponse(int from, VoteResponse m)
    {
        bool counts = m.Trial ? Role == Role.TrialCandidate && m.Term == Term + 1 : Role == Role.Candidate && m.Term == Term;
        if (counts && m.Granted && _votes.Add(from) && _votes.Count >= Quorum)
        {
            WinRound(m.Trial);
        }
    }

    private void WinRound(bool trial)
    {
        if (trial)
        {
            Campaign(trial: false);
            return;
        }

        Role = Role.Leader;
        Leader = Id;
        _elapsed = _sinceQuorum = 0;
        _successor = null;
        _progress.Clear();
        foreach (int peer in _peers)
        {
            _progress[peer] = new Progress { Next = _log.LastIndex + 1 };
        }

        AppendOwn([]);
        Broadcast();
        AdvanceCommit();
    }

    private void OnAppend(int from, AppendRequest m)
    {
        Follow(from);
        long previous = m.PreviousIndex;
        if (previous > _log.LastIndex)
        {
            Send(from, new AppendResponse(Term, false, _log.LastIndex + 1, m.Round));
            return;
        }

        // Entries inside our snapshot are committed, so they match by definition.
        if (previous >= _log.SnapshotIndex && _log.TermAt(previous) != m.PreviousTerm)
        {
            Send(from, new AppendResponse(Term, false, _log.FirstOfTerm(previous), m.Round));
            return;
        }

        if (Bug == PlantedBug.CutsLogOnEveryAppend && previous >= _log.SnapshotIndex && previous < _log.LastIndex)
        {
            Cut(previous + 1);
        }

        foreach (LogEntry entry in m.Entries)
        {
            if (entry.Index <= _log.SnapshotIndex || _log.TermAt(entry.Index) == entry.Term)
            {
                continue; // Already here. Messages can arrive late or twice, so never cut a log that agrees.
            }

            if (entry.Index <= _log.LastIndex)
            {
                Cut(entry.Index);
            }

            _log.Append(entry);
        }

        long matched = previous + m.Entries.Count;
        Commit = Math.Max(Commit, Math.Min(m.Commit, matched));
        Send(from, new AppendResponse(Term, true, matched, m.Round));
    }

    private void OnSnapshot(int from, SnapshotRequest m)
    {
        Follow(from);
        if (m.Snapshot.Index > Commit)
        {
            _log.Fold(m.Snapshot);
            _received = m.Snapshot;
            Commit = _handedOver = m.Snapshot.Index;
            _firstUnsaved = _log.LastIndex + 1;
        }

        Send(from, new AppendResponse(Term, true, m.Snapshot.Index, m.Round));
    }

    private void OnAppendResponse(int from, AppendResponse m)
    {
        if (Role != Role.Leader)
        {
            return;
        }

        Progress progress = _progress[from];
        progress.Heard = true;
        progress.Round = Math.Max(progress.Round, m.Round);
        if (m.Success)
        {
            if (m.Index > progress.Match)
            {
                progress.Match = m.Index;
                progress.Next = Math.Max(progress.Next, m.Index + 1);
                AdvanceCommit();
            }

            if (progress.Next <= _log.LastIndex)
            {
                SendEntries(from, progress);
            }

            if (_successor == from && progress.Match == _log.LastIndex)
            {
                Send(from, new TakeOver(Term));
            }
        }
        else if (m.Index < progress.Next)
        {
            progress.Next = Math.Max(progress.Match + 1, m.Index);
            SendEntries(from, progress);
        }

        ConfirmReads();
    }

    private void AdvanceCommit()
    {
        long[] matches = [_log.LastIndex, .. _progress.Values.Select(p => p.Match)];
        Array.Sort(matches);
        long candidate = matches[matches.Length - Quorum];

        // An entry from an earlier term can sit on a majority and still be overwritten (figure 8 of the
        // Raft paper), so only entries of this term count. Older ones are committed along with them.
        if (candidate > Commit && (_log.TermAt(candidate) == Term || Bug == PlantedBug.CommitsOldTermsByCounting))
        {
            Commit = candidate;
        }
    }

    private void ConfirmReads()
    {
        for (int i = 0; i < _reads.Count;)
        {
            PendingRead read = _reads[i];
            if (1 + _progress.Values.Count(p => p.Round >= read.Round) < Quorum)
            {
                break; // Rounds only grow, so later reads cannot be confirmed either.
            }

            _readOutcomes.Add(new ReadOutcome(read.Id, true));
            _reads.RemoveAt(i);
        }
    }

    private void Broadcast()
    {
        foreach ((int peer, Progress progress) in _progress)
        {
            SendEntries(peer, progress);
        }
    }

    private void SendEntries(int peer, Progress progress)
    {
        long previous = progress.Next - 1;
        if (_log.TermAt(previous) is not { } previousTerm)
        {
            Snapshot snapshot = _log.Snapshot!;
            Send(peer, new SnapshotRequest(Term, snapshot, _round));
            progress.Next = snapshot.Index + 1;
            return;
        }

        IReadOnlyList<LogEntry> entries = _log.Slice(progress.Next, previous + _options.MaxEntriesPerMessage);
        Send(peer, new AppendRequest(Term, previous, previousTerm, entries, Commit, _round));

        // Assume it arrives. If it does not, the next message is refused and Next moves back.
        progress.Next += entries.Count;
    }

    private void AppendOwn(byte[] data) => _log.Append(new LogEntry(_log.LastIndex + 1, Term, data));

    private void Cut(long index)
    {
        if (index <= Commit && Bug == PlantedBug.None)
        {
            throw new InvalidOperationException($"Refusing to cut entry {index}: {Commit} is already committed.");
        }

        _log.CutFrom(index);
        _firstUnsaved = Math.Min(_firstUnsaved, index);
    }

    private void Follow(int leader)
    {
        if (Role != Role.Follower)
        {
            BecomeFollower(Term, leader);
        }

        Leader = leader;
        _elapsed = 0;
    }

    private void BecomeFollower(long term, int? leader)
    {
        if (term > Term)
        {
            SetHard(new HardState(term, null));
        }

        if (Role == Role.Leader)
        {
            RestartElectionTimer();
        }

        Role = Role.Follower;
        Leader = leader;
        _successor = null;
        _progress.Clear();
        _readOutcomes.AddRange(_reads.Select(r => new ReadOutcome(r.Id, false)));
        _reads.Clear();
    }

    private void SetHard(HardState state)
    {
        _hard = state;
        _hardChanged = true;
    }

    private void RestartElectionTimer()
    {
        _elapsed = 0;
        _timeout = _options.ElectionTicks + _random.Next(_options.ElectionTicks);
    }

    private void Send(int to, Message message) => _outbox.Add(new Envelope(Id, to, message));

    private sealed class Progress
    {
        public long Next { get; set; }

        public long Match { get; set; }

        public long Round { get; set; }

        public bool Heard { get; set; }
    }

    private readonly record struct PendingRead(long Id, long Round);
}
