using System.IO.Hashing;
using Quayside.Gate;
using Quayside.Raft;

namespace Quayside.Simulation;

public sealed record Finding(string Check, string Detail, long AtMilliseconds);

public sealed record RunResult(int Seed, Finding? Finding, RunCounts Counts, IReadOnlyList<Operation> History);

public sealed record RunCounts
{
    public int Servers { get; set; }

    public int Elections { get; set; }

    public int Crashes { get; set; }

    public int NetworkSplits { get; set; }

    public int MessagesSent { get; set; }

    public int MessagesLost { get; set; }

    public int Snapshots { get; set; }

    public int Unanswered { get; set; }
}

/// <summary>
/// A whole cluster, its network, its disks and its clients in one thread, driven by one seed.
/// Time is a number in a queue, so a run covering twenty seconds takes a few milliseconds, and
/// a failure can be replayed exactly.
/// </summary>
public sealed class World
{
    private const int TickMilliseconds = 20;
    private const int QuietStart = 1_500;
    private const int FaultsEnd = 9_000;
    private const int Deadline = 40_000;
    private const int MostMessages = 100_000;
    private const int Capacity = 3;
    private const int Clients = 5;
    private const int OperationsPerClient = 8;
    private const int TriesPerOperation = 40;
    private static readonly DateTimeOffset Epoch = new(2027, 1, 4, 0, 0, 0, TimeSpan.Zero);
    private static readonly DateTimeOffset[] Slots = [Epoch.AddDays(2), Epoch.AddDays(2).AddHours(1)];

    private readonly int _seed;
    private readonly PlantedBug _bug;
    private readonly Random _random;
    private readonly PriorityQueue<Action, (long, long)> _queue = new();
    private readonly List<Server> _servers = [];
    private readonly HashSet<(int, int)> _cut = [];
    private readonly Dictionary<long, int> _leaders = [];
    private readonly Dictionary<long, Chosen> _chosen = [];
    private readonly List<Operation> _history = [];
    private readonly RunCounts _counts = new();
    private readonly double _loss;
    private readonly double _duplicates;
    private readonly int _snapshotEvery;
    private readonly int _batch;
    private readonly int _slowest;
    private readonly int _longestOutage;
    private readonly double _newLeadersFail;
    private long _now;
    private long _sequence;
    private int _clientsLeft = Clients;
    private int _containers;
    private Finding? _finding;

    private World(int seed, PlantedBug bug)
    {
        _seed = seed;
        _bug = bug;
        _random = new Random(seed);
        _loss = Pick(0, 0.02, 0.15);
        _duplicates = Pick(0, 0.1);
        _snapshotEvery = (int)Pick(6, 20, 1_000);
        _batch = (int)Pick(1, 2, 8);
        _slowest = (int)Pick(25, 25, 180);
        _longestOutage = (int)Pick(60, 400, 1_500);
        _newLeadersFail = Pick(0, 0, 0.5);
        _counts.Servers = (int)Pick(3, 3, 5);
        int[] members = [.. Enumerable.Range(1, _counts.Servers)];
        foreach (int id in members)
        {
            _servers.Add(new Server(id, members, new SimulatedDisk(new Random(_random.Next()))));
        }
    }

    public static RunResult Run(int seed, PlantedBug bug = PlantedBug.None) => new World(seed, bug).Run();

    private RunResult Run()
    {
        foreach (Server server in _servers)
        {
            Start(server);
        }

        SetUp(0);
        while (_finding is null && _queue.TryDequeue(out Action? action, out (long At, long) when))
        {
            _now = when.At;
            if (_now > Deadline)
            {
                Report("never settled", $"{_clientsLeft} clients still waiting, applied {string.Join(", ", _servers.Select(s => s.Replica?.Applied))}");
                break;
            }

            action();
            if (_clientsLeft == 0 && _now > FaultsEnd && Settled())
            {
                break;
            }
        }

        if (_finding is null)
        {
            CompareCopies();
        }

        if (_finding is null && !HistoryChecker.IsExplained(_history, Capacity))
        {
            Report("untrue answer", "no order of the requests explains what the clients were told");
        }

        _counts.Unanswered = _history.Count(o => o.Answer is null);
        return new RunResult(_seed, _finding, _counts, _history);
    }

    // ---- servers ----

    private void Start(Server server)
    {
        server.Book = new GateBook(_bug);
        server.Life++;
        int life = server.Life;
        try
        {
            server.Replica = new Replica(
                server.Id,
                server.Members,
                new RaftOptions { MaxEntriesPerMessage = _batch },
                server.Disk,
                server.Book,
                Deliver,
                new Random(_random.Next()),
                _snapshotEvery,
                _bug);
        }
        catch (PowerCutException)
        {
            Crash(server); // The power can also go while the server is still starting.
            return;
        }

        server.Replica.EntryApplied += entry => OnApplied(server, entry);

        // Clocks run up to ten per cent fast or slow.
        server.TickEvery = TickMilliseconds + _random.Next(-2, 3);
        After(_random.Next(1, server.TickEvery + 1), () => Tick(server, life));
    }

    private void Tick(Server server, int life)
    {
        if (server.Life != life || server.Replica is null)
        {
            return;
        }

        Step(server, r => r.Tick());
        After(server.TickEvery, () => Tick(server, life));
    }

    private void Step(Server server, Action<Replica> action)
    {
        if (server.Replica is not { } replica)
        {
            return;
        }

        bool led = replica.Node.Role == Role.Leader;
        long folded = replica.Node.SnapshotIndex;
        try
        {
            action(replica);
            if (replica.Node.Role == Role.Leader && !led)
            {
                OnElected(server.Id, replica.Node);
                CutShort(server);
            }

            replica.Flush();
        }
        catch (PowerCutException)
        {
            Crash(server);
            return;
        }

        _counts.Snapshots += replica.Node.SnapshotIndex > folded ? 1 : 0;
    }

    private void Crash(Server server)
    {
        _counts.Crashes++;
        server.Replica = null;
        server.Life++;
        server.Disk.LosePower();
        After(_random.Next(10, _longestOutage), () => Start(server));
    }

    /// <summary>The first moments of a new leader are the riskiest, so some runs switch it off right then.</summary>
    private void CutShort(Server server)
    {
        if (_now is > QuietStart and < FaultsEnd && _random.NextDouble() < _newLeadersFail)
        {
            int life = server.Life;
            After(_random.Next(1, 80), () =>
            {
                if (server.Life == life)
                {
                    Crash(server);
                }
            });
        }
    }

    // ---- checks that can see everything ----

    private void OnElected(int id, RaftNode node)
    {
        _counts.Elections++;
        if (!_leaders.TryAdd(node.Term, id) && _leaders[node.Term] != id)
        {
            Report("two leaders", $"servers {_leaders[node.Term]} and {id} both lead term {node.Term}");
        }

        // The promise covers entries confirmed in earlier terms. A server can still win an old term from
        // votes that arrived late, and it may lack what a newer leader has confirmed. It is harmless,
        // because nobody will follow it.
        foreach ((long index, Chosen entry) in _chosen)
        {
            if (entry.SeenInTerm < node.Term && index > node.SnapshotIndex && node.TermAt(index) != entry.Term)
            {
                Report("lost entry", $"server {id} was elected without entry {index}, which was already confirmed");
                return;
            }
        }
    }

    private void OnApplied(Server server, LogEntry entry)
    {
        var mark = new Chosen(entry.Term, Crc32.HashToUInt32(entry.Data), server.Replica!.Node.Term);
        if (!_chosen.TryAdd(entry.Index, mark) && _chosen[entry.Index] with { SeenInTerm = mark.SeenInTerm } != mark)
        {
            Report("copies differ", $"server {server.Id} applied a different entry {entry.Index}");
        }

        if (Slots.Any(s => server.Book.Slot(s) is { } view && view.Booked > view.Lorries))
        {
            Report("slot overbooked", $"server {server.Id}, entry {entry.Index}");
        }
    }

    private bool Settled() =>
        _servers.All(s => s.Replica is not null && s.Replica.Applied == _servers[0].Replica!.Applied && s.Replica.Applied == s.Replica.Node.LastIndex);

    private void CompareCopies()
    {
        if (_servers.Select(s => s.Book.Digest()).Distinct().Count() > 1)
        {
            Report("copies differ", "the books are not the same after everything calmed down");
        }
    }

    private void Report(string check, string detail) => _finding ??= new Finding(check, detail, _now);

    // ---- network ----

    private void Deliver(Envelope envelope) =>
        Transmit(envelope.From, envelope.To, () => Step(_servers[envelope.To - 1], r => r.Receive(envelope.From, envelope.Message)));

    /// <summary>Clients are number 0. They have a bad line too, but are never cut off on purpose.</summary>
    private void Transmit(int from, int to, Action arrive)
    {
        if (++_counts.MessagesSent > MostMessages)
        {
            Report("message storm", $"more than {MostMessages} messages, about fifty times the usual number");
        }

        bool calm = _now is < QuietStart or > FaultsEnd;
        if (_cut.Contains((from, to)) || (!calm && _random.NextDouble() < _loss))
        {
            _counts.MessagesLost++;
            return;
        }

        After(Delay(calm), arrive);
        if (!calm && _random.NextDouble() < _duplicates)
        {
            After(Delay(calm), arrive);
        }
    }

    private int Delay(bool calm) => !calm && _random.Next(20) == 0 ? _random.Next(100, 900) : _random.Next(1, calm ? 25 : _slowest);

    // ---- faults ----

    private void CauseTrouble()
    {
        if (_now >= FaultsEnd)
        {
            _cut.Clear();
            foreach (Server server in _servers)
            {
                server.Disk.FailNextWrite = false;
            }

            return;
        }

        Server victim = _random.Next(2) == 0
            ? _servers.Find(s => s.Replica?.Node.Role == Role.Leader) ?? _servers[0]
            : _servers[_random.Next(_servers.Count)];
        switch (_random.Next(6))
        {
            case 0 when victim.Replica is not null:
                Crash(victim);
                break;
            case 1:
                victim.Disk.FailNextWrite = true;
                break;
            case 2:
                Split([victim.Id], bothWays: true);
                break;
            case 3:
                Split([victim.Id], bothWays: false);
                break;
            case 4:
                Split([.. _servers.Where(_ => _random.Next(2) == 0).Select(s => s.Id)], bothWays: true);
                break;
            default:
                int next = _servers[_random.Next(_servers.Count)].Id;
                Step(victim, r => r.Node.TransferTo(next));
                break;
        }

        After(_random.Next(100, 900), CauseTrouble);
    }

    private void Split(IReadOnlyList<int> side, bool bothWays)
    {
        _counts.NetworkSplits++;
        List<(int, int)> links = [];
        foreach (int inside in side)
        {
            foreach (int outside in _servers.Select(s => s.Id).Except(side))
            {
                links.Add((inside, outside));
                if (bothWays)
                {
                    links.Add((outside, inside));
                }
            }
        }

        _cut.UnionWith(links);
        After(_random.Next(200, 2_000), () => _cut.ExceptWith(links));
    }

    // ---- clients ----

    /// <summary>Opens two slots before the trouble starts.</summary>
    private void SetUp(int step)
    {
        if (step == 3)
        {
            After(Math.Max(1, QuietStart - _now), () =>
            {
                CauseTrouble();
                for (int i = 1; i <= Clients; i++)
                {
                    int client = i;
                    After(_random.Next(1, 300), () => NextOperation(client, OperationsPerClient, []));
                }
            });
            return;
        }

        Ask(
            0,
            (server, answer) => Write(server, step == 0
                ? new SetRules(Clock, new GateRules { LargestSharePercent = 100 })
                : new SetCapacity(Clock, Slots[step - 1], Capacity), answer),
            _ => SetUp(step + 1));
    }

    private DateTimeOffset Clock => Epoch.AddMilliseconds(_now);

    private void NextOperation(int client, int left, List<Held> mine)
    {
        if (left == 0)
        {
            _clientsLeft--;
            return;
        }

        int number = _history.Count;
        int slot = _random.Next(2);
        string key = $"k{number}";
        string haulier = $"haulier-{client}";
        Held? held = mine.Count > 0 && _random.Next(100) < 45 ? mine[_random.Next(mine.Count)] : null;
        Operation operation;
        Func<GateCommand>? command;
        if (held is not null && _random.Next(2) == 0)
        {
            mine.Remove(held);
            operation = new Operation(OperationKind.Cancel, held.Slot, held.Operation, ++_sequence);
            command = () => new Cancel(Clock, haulier, key, held.BookingId);
        }
        else if (held is not null)
        {
            slot = 1 - held.Slot;
            operation = new Operation(OperationKind.Move, slot, held.Operation, ++_sequence);
            command = () => new Move(Clock, haulier, key, held.BookingId, Slots[slot]);
        }
        else if (_random.Next(100) < 55)
        {
            string container = ContainerNumber.Create("QAYU", ++_containers);
            operation = new Operation(OperationKind.Book, slot, -1, ++_sequence);
            command = () => new Book(Clock, haulier, key, container, "AB12 CDE", Slots[slot]);
        }
        else
        {
            operation = new Operation(OperationKind.View, slot, -1, ++_sequence);
            command = null;
        }

        _history.Add(operation);
        Ask(
            TriesPerOperation,
            command is null
                ? (server, answer) => View(server, slot, answer)
                : (server, answer) => Write(server, command(), answer),
            answer =>
            {
                Record(operation, number, answer, held, mine);
                After(_random.Next(1, 700), () => NextOperation(client, left - 1, mine));
            });
    }

    private void Record(Operation operation, int number, Answer? answer, Held? held, List<Held> mine)
    {
        if (answer is not { } known)
        {
            if (held is not null)
            {
                mine.Remove(held); // Nobody knows where this lorry is booked now, so leave it alone.
            }

            return;
        }

        operation.Returned = ++_sequence;
        if (known.Result is not { } result)
        {
            operation.Answer = known.Booked;
            return;
        }

        // Every other refusal is impossible here, so it is given a number no order can explain.
        operation.Answer = result.Outcome switch
        {
            Outcome.Ok => 1,
            Outcome.SlotFull => 0,
            _ => -1,
        };
        if (result is { Ok: true, Booking: { } booking } && operation.Kind != OperationKind.Cancel)
        {
            mine.Remove(held!);
            mine.Add(new Held(booking.Id, operation.Kind == OperationKind.Book ? number : operation.Target, operation.Slot));
        }
    }

    /// <summary>Sends a request, and sends it again elsewhere until there is an answer. Zero tries means for ever.</summary>
    private void Ask(int tries, Action<Server, Action<Answer?>> request, Action<Answer?> done)
    {
        bool finished = false;
        int attempt = 0;
        Try();

        void Try()
        {
            if (finished)
            {
                return;
            }

            if (tries > 0 && attempt == tries)
            {
                finished = true;
                done(null);
                return;
            }

            int current = ++attempt;
            Server server = _servers[_random.Next(_servers.Count)];
            Transmit(0, server.Id, () => request(server, answer => Transmit(server.Id, 0, () => OnAnswer(answer, current))));
            After(400, () => Again(current));
        }

        void OnAnswer(Answer? answer, int current)
        {
            if (finished)
            {
                return;
            }

            if (answer is null)
            {
                After(_random.Next(20, 80), () => Again(current));
                return;
            }

            finished = true;
            done(answer);
        }

        void Again(int current)
        {
            if (current == attempt)
            {
                Try();
            }
        }
    }

    private void Write(Server server, GateCommand command, Action<Answer?> answer) =>
        Step(server, r => r.Write(GateJson.Encode(command), reply => answer(
            reply.Verdict == Verdict.Done ? new Answer(GateJson.DecodeResult(reply.Result!), 0) : null)));

    private void View(Server server, int slot, Action<Answer?> answer)
    {
        GateBook book = server.Book;
        Step(server, r => r.Read(ready => answer(ready && book.Slot(Slots[slot]) is { } view ? new Answer(null, view.Booked) : null)));
    }

    private void After(long delay, Action action) => _queue.Enqueue(action, (_now + delay, ++_sequence));

    private double Pick(params double[] options) => options[_random.Next(options.Length)];

    /// <summary>A confirmed entry, and the term of the server that applied it first.</summary>
    private readonly record struct Chosen(long Term, uint Hash, long SeenInTerm);

    private readonly record struct Answer(GateResult? Result, int Booked);

    private sealed record Held(long BookingId, int Operation, int Slot);

    private sealed class Server(int id, IReadOnlyList<int> members, SimulatedDisk disk)
    {
        public int Id { get; } = id;

        public IReadOnlyList<int> Members { get; } = members;

        public SimulatedDisk Disk { get; } = disk;

        public GateBook Book { get; set; } = new();

        public Replica? Replica { get; set; }

        public int Life { get; set; }

        public int TickEvery { get; set; }
    }
}
