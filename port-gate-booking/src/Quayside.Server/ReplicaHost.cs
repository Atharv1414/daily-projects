using System.Threading.Channels;
using Quayside.Gate;
using Quayside.Raft;

namespace Quayside.Server;

public sealed record ServerStatus(
    int Id, Role Role, long Term, int? Leader, long Commit, long Applied, long SnapshotIndex, string Digest);

/// <summary>
/// Runs the replica on one loop, so nothing in it needs a lock. Whatever has queued up is handled
/// together and saved with one disk flush, which is where most of the write speed comes from.
/// </summary>
public sealed partial class ReplicaHost : BackgroundService
{
    private const int MostPerRound = 512;

    private readonly ServerSettings _settings;
    private readonly PeerLinks _links;
    private readonly ILogger<ReplicaHost> _logger;
    private readonly GateBook _book = new();
    private readonly Channel<Action<Replica>> _work = Channel.CreateBounded<Action<Replica>>(
        new BoundedChannelOptions(8_192) { SingleReader = true, FullMode = BoundedChannelFullMode.Wait });

    private volatile int _leader;

    public ReplicaHost(ServerSettings settings, PeerLinks links, ILogger<ReplicaHost> logger)
    {
        _settings = settings;
        _links = links;
        _logger = logger;
    }

    /// <summary>The leader's address, if this server knows of one other than itself.</summary>
    public Uri? LeaderElsewhere
    {
        get
        {
            int leader = _leader;
            return leader == 0 || leader == _settings.Id ? null : _settings.Members.First(m => m.Id == leader).Url;
        }
    }

    public bool IsLeader => _leader == _settings.Id;

    public async Task<(Verdict Verdict, GateResult? Result)> WriteAsync(GateCommand command, CancellationToken cancel)
    {
        byte[] bytes = GateJson.Encode(command);
        Reply? reply = await AskAsync<Reply?>((replica, answer) => replica.Write(bytes, r => answer(r)), cancel);
        return reply is not { } known
            ? (Verdict.Unknown, null)
            : (known.Verdict, known.Result is null ? null : GateJson.DecodeResult(known.Result));
    }

    /// <summary>Reads after the leader has confirmed it still is the leader. Returns null if it is not.</summary>
    public Task<T?> ReadAsync<T>(Func<GateBook, T> read, CancellationToken cancel)
        where T : class =>
        AskAsync<T?>((replica, answer) => replica.Read(ready => answer(ready ? read(_book) : null)), cancel);

    public async Task<bool> TransferAsync(int successor, CancellationToken cancel) =>
        await AskAsync<bool>((replica, answer) => answer(replica.Node.TransferTo(successor)), cancel);

    public Task<ServerStatus?> StatusAsync(CancellationToken cancel) =>
        AskAsync<ServerStatus?>(
            (replica, answer) => answer(new ServerStatus(
                _settings.Id,
                replica.Node.Role,
                replica.Node.Term,
                replica.Node.Leader,
                replica.Node.Commit,
                replica.Applied,
                replica.Node.SnapshotIndex,
                _book.Digest())),
            cancel);

    /// <summary>Messages from other servers may be dropped when the queue is full. Requests from people wait.</summary>
    public void Receive(int from, IReadOnlyList<Message> messages) => _work.Writer.TryWrite(replica =>
    {
        foreach (Message message in messages)
        {
            replica.Receive(from, message);
        }
    });

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        await Task.Yield();
        using var disk = new FolderDisk(_settings.DataFolder);
        var replica = new Replica(
            _settings.Id,
            [.. _settings.Members.Select(m => m.Id)],
            new RaftOptions(),
            disk,
            _book,
            _links.Send,
            Random.Shared,
            _settings.SnapshotEvery);
        LogStarted(_settings.Id, replica.Node.Term, replica.Node.LastIndex);
        Task ticking = TickAsync(stoppingToken);
        while (await _work.Reader.WaitToReadAsync(stoppingToken))
        {
            for (int i = 0; i < MostPerRound && _work.Reader.TryRead(out Action<Replica>? work); i++)
            {
                work(replica);
            }

            replica.Flush();
            int leader = replica.Node.Leader ?? 0;
            if (leader != _leader)
            {
                _leader = leader;
                LogLeader(_settings.Id, leader, replica.Node.Term);
            }
        }

        await ticking;
    }

    private async Task TickAsync(CancellationToken stop)
    {
        using var timer = new PeriodicTimer(TimeSpan.FromMilliseconds(_settings.TickMilliseconds));
        while (await timer.WaitForNextTickAsync(stop))
        {
            _work.Writer.TryWrite(replica => replica.Tick());
        }
    }

    /// <summary>Puts work on the loop and waits for its answer. No answer in time gives the default value.</summary>
    private async Task<T?> AskAsync<T>(Action<Replica, Action<T>> ask, CancellationToken cancel)
    {
        var answer = new TaskCompletionSource<T>(TaskCreationOptions.RunContinuationsAsynchronously);
        await _work.Writer.WriteAsync(replica => ask(replica, value => answer.TrySetResult(value)), cancel);
        try
        {
            return await answer.Task.WaitAsync(TimeSpan.FromMilliseconds(_settings.AnswerWithinMilliseconds), cancel);
        }
        catch (TimeoutException)
        {
            return default;
        }
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Server {Id} started in term {Term} with {Entries} entries")]
    private partial void LogStarted(int id, long term, long entries);

    [LoggerMessage(Level = LogLevel.Information, Message = "Server {Id} now follows {Leader} (0 means nobody) in term {Term}")]
    private partial void LogLeader(int id, int leader, long term);
}

/// <summary>Every few minutes the leader records missed bookings and clears out old ones.</summary>
public sealed class Housekeeping(ReplicaHost host, TimeProvider time) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using var timer = new PeriodicTimer(TimeSpan.FromMinutes(5), time);
        while (await timer.WaitForNextTickAsync(stoppingToken))
        {
            if (host.IsLeader)
            {
                await host.WriteAsync(new CloseDay(time.GetUtcNow()), stoppingToken);
            }
        }
    }
}
