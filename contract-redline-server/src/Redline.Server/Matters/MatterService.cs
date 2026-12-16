using System.Collections.Concurrent;
using Microsoft.AspNetCore.SignalR;
using Microsoft.Extensions.Options;
using Redline.Core.Crdt;
using Redline.Core.Review;
using Redline.Server.Persistence;

namespace Redline.Server.Matters;

public sealed record JoinResult(int Replica, string Party, Role Role, IReadOnlyList<Op> Ops);

/// <summary>
/// How far the server got. A refused operation stops the batch: everything before it is stored,
/// and the client has to rebuild from the server's copy because its own has diverged.
/// </summary>
public sealed record SubmitResult(long ConfirmedThrough, int Stored, Refusal? Refusal);

public sealed record AuditReport(long Operations, bool Intact, long? FirstBrokenSeq);

/// <summary>Every use case, with access checked first and one lock per contract.</summary>
public sealed partial class MatterService(
    MatterStore store,
    IHubContext<NegotiationHub> hub,
    TimeProvider clock,
    IOptions<RedlineOptions> options,
    ILogger<MatterService> logger) : IDisposable
{
    private readonly ConcurrentDictionary<string, LiveMatter> _live = new(StringComparer.Ordinal);
    private readonly SemaphoreSlim _loading = new(1, 1);

    public async Task<Matter> CreateAsync(string user, string title, string draft, IReadOnlyList<Participant> participants, CancellationToken ct)
    {
        Validate(user, title, draft, participants);
        var now = clock.GetUtcNow();
        var matter = new Matter(Guid.NewGuid().ToString("N")[..12], title.Trim(), user, now, participants);
        var op = new InsertOp(new OpId(0, 1), "draft", null, null, Side.Right, draft.ReplaceLineEndings("\n"));
        await store.CreateAsync(matter, Seal(matter.Id, 1, MatterStore.GenesisHash, user, now, op), ct);
        LogCreated(matter.Id, participants.Count);
        return matter;
    }

    private static void Validate(string user, string title, string draft, IReadOnlyList<Participant> participants)
    {
        if (string.IsNullOrWhiteSpace(title) || title.Length > 200)
        {
            throw new InvalidRequestException("The title needs between 1 and 200 characters.");
        }

        if (string.IsNullOrEmpty(draft) || draft.Length > Gatekeeper.MaxInsertLength || !TextRules.IsWellFormed(draft))
        {
            throw new InvalidRequestException($"The draft needs between 1 and {Gatekeeper.MaxInsertLength} characters of valid text.");
        }

        if (participants.Any(p => string.IsNullOrWhiteSpace(p.User) || string.IsNullOrWhiteSpace(p.Party) || !Enum.IsDefined(p.Role))
            || participants.DistinctBy(p => p.User).Count() != participants.Count)
        {
            throw new InvalidRequestException("Every participant needs a user name, a side and a role, and may appear once.");
        }

        var sides = participants.Where(p => p.Role == Role.Approver).Select(p => p.Party).Distinct().Count();
        if (sides != 2 || participants.Select(p => p.Party).Distinct().Count() != 2)
        {
            throw new InvalidRequestException("A negotiation needs exactly two sides, each with at least one approver.");
        }

        if (!participants.Any(p => p.User == user))
        {
            throw new InvalidRequestException("You have to be one of the participants.");
        }
    }

    public Task<IReadOnlyList<(string Id, string Title, string Party, string Role)>> ListAsync(string user, CancellationToken ct) =>
        store.ListForAsync(user, ct);

    public async Task<JoinResult> JoinAsync(string matterId, string user, string device, VersionVector seen, CancellationToken ct)
    {
        if (string.IsNullOrWhiteSpace(device) || device.Length > 64)
        {
            throw new InvalidRequestException("The device name needs between 1 and 64 characters.");
        }

        var (live, me) = await OpenAsync(matterId, user, ct);
        var replica = await store.ReplicaForAsync(matterId, user, device, ct);
        return await LockedAsync(live, () => Task.FromResult(new JoinResult(replica, me.Party, me.Role, live.Since(seen))), ct);
    }

    /// <summary>
    /// Stores a batch from one replica. Sending the same batch again is safe: operations already
    /// stored are skipped, as long as they say the same thing.
    /// </summary>
    public async Task<SubmitResult> SubmitAsync(
        string matterId, string user, IReadOnlyList<Op> ops, CancellationToken ct, string? exceptConnection = null)
    {
        ArgumentNullException.ThrowIfNull(ops);
        if (ops.Count == 0 || ops.Count > options.Value.MaxBatch || ops.Any(o => o is null || o.Id.Replica != ops[0].Id.Replica))
        {
            throw new InvalidRequestException($"A batch holds 1 to {options.Value.MaxBatch} operations from one replica.");
        }

        var (live, me) = await OpenAsync(matterId, user, ct);
        var replica = ops[0].Id.Replica;
        if (await store.OwnerOfAsync(matterId, replica, ct) != user)
        {
            throw new AccessDeniedException("That replica number belongs to someone else. Join first.");
        }

        return await LockedAsync(live, () => StoreAsync(live, new Author(replica, me.Party, me.Role), user, ops, exceptConnection, ct), ct);
    }

    private async Task<SubmitResult> StoreAsync(
        LiveMatter live, Author author, string user, IReadOnlyList<Op> ops, string? exceptConnection, CancellationToken ct)
    {
        var stored = new List<StoredOp>();
        var fresh = new List<Op>();
        Refusal? refusal = null;
        try
        {
            foreach (var op in ops)
            {
                if (live.Document.Version.Contains(op.Id))
                {
                    if (live.Stored(op.Id) is { } known && MatterStore.Serialise(known) == MatterStore.Serialise(op))
                    {
                        continue;
                    }

                    refusal = new Refusal(RefusalReason.Conflict, $"{op.Id} is already stored with different content.");
                    break;
                }

                refusal = Gatekeeper.Check(live.Document, op, author);
                if (refusal is not null)
                {
                    break;
                }

                // Later operations are checked against earlier ones, so apply as we go.
                var sealedOp = Seal(live.Matter.Id, live.LastSeq + 1, live.LastHash, user, clock.GetUtcNow(), op);
                live.Add(op, sealedOp);
                stored.Add(sealedOp);
                fresh.Add(op);
            }

            if (stored.Count > 0)
            {
                await store.AppendAsync(live.Matter.Id, stored, ct);
            }
        }
        catch
        {
            // Memory is ahead of the disk. Forget this copy and let the next request reload it.
            _live.TryRemove(KeyValuePair.Create(live.Matter.Id, live));
            live.Abandon();
            throw;
        }

        if (fresh.Count > 0)
        {
            // Sent inside the lock so every client receives operations in log order.
            var audience = exceptConnection is null
                ? hub.Clients.Group(live.Matter.Id)
                : hub.Clients.GroupExcept(live.Matter.Id, exceptConnection);
            await audience.SendAsync(NegotiationHub.OpsMessage, live.Matter.Id, fresh, CancellationToken.None);
        }

        if (refusal is not null)
        {
            LogRefused(live.Matter.Id, author.Replica, refusal.Reason, refusal.Message);
        }

        return new SubmitResult(live.Document.Version[author.Replica], stored.Count, refusal);
    }

    /// <summary>
    /// Accepts or rejects over plain HTTP. <paramref name="through"/> is the change's lastCounter as
    /// the reviewer saw it, so wording added since then stays undecided.
    /// </summary>
    public async Task<ChangeSummary> DecideAsync(
        string matterId, string user, OpId changeId, long through, Verdict verdict, CancellationToken ct)
    {
        var (live, me) = await OpenAsync(matterId, user, ct);
        var replica = await store.ReplicaForAsync(matterId, user, "http", ct);
        return await LockedAsync(
            live,
            async () =>
            {
                if (live.Document.FindChange(changeId) is null)
                {
                    throw new NotFoundException($"There is no change {changeId}.");
                }

                var id = new OpId(replica, live.Document.Version[replica] + 1);
                var op = new DecideOp(id, me.Party, changeId, through, verdict, live.Document.DecisionsOn(changeId));
                var result = await StoreAsync(live, new Author(replica, me.Party, me.Role), user, [op], null, ct);
                return result.Refusal is { } refusal
                    ? throw new RefusedException(refusal)
                    : live.Document.FindChange(changeId)!;
            },
            ct);
    }

    /// <summary>Reads the document under its lock.</summary>
    public async Task<T> ReadAsync<T>(string matterId, string user, Func<Matter, ContractDocument, T> read, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(read);
        var (live, _) = await OpenAsync(matterId, user, ct);
        return await LockedAsync(live, () => Task.FromResult(read(live.Matter, live.Document)), ct);
    }

    public async Task<IssuedVersion> IssueAsync(string matterId, string user, string label, CancellationToken ct)
    {
        if (string.IsNullOrWhiteSpace(label) || label.Length > 100)
        {
            throw new InvalidRequestException("The label needs between 1 and 100 characters.");
        }

        var (live, me) = await OpenAsync(matterId, user, ct);
        if (me.Role != Role.Approver)
        {
            throw new AccessDeniedException("Only an approver can issue a version.");
        }

        return await LockedAsync(
            live,
            () => store.IssueAsync(matterId, label.Trim(), live.LastSeq, live.Document.Fingerprint(), user, clock.GetUtcNow(), ct),
            ct);
    }

    public async Task<IReadOnlyList<IssuedVersion>> VersionsAsync(string matterId, string user, CancellationToken ct)
    {
        await OpenAsync(matterId, user, ct);
        return await store.VersionsAsync(matterId, ct);
    }

    /// <summary>The contract exactly as it stood when a version was issued, rebuilt from the log.</summary>
    public async Task<ContractDocument> AtVersionAsync(string matterId, string user, int number, CancellationToken ct)
    {
        var versions = await VersionsAsync(matterId, user, ct);
        var version = versions.FirstOrDefault(v => v.Number == number) ?? throw new NotFoundException($"There is no version {number}.");
        var (live, _) = await OpenAsync(matterId, user, ct);
        var ops = await LockedAsync(live, () => Task.FromResult(live.Log.Take((int)version.ThroughSeq).ToList()), ct);
        var document = new ContractDocument();
        ops.ForEach(op => document.Apply(op));
        return document.Fingerprint() == version.Fingerprint
            ? document
            : throw new InvalidDataException($"Version {number} no longer matches its fingerprint.");
    }

    public async Task<IReadOnlyList<StoredOp>> AuditAsync(string matterId, string user, long after, int limit, CancellationToken ct)
    {
        await OpenAsync(matterId, user, ct);
        return await store.LogAsync(matterId, ct, after, Math.Clamp(limit, 1, 1_000));
    }

    /// <summary>Recomputes the hash chain from what is on disk.</summary>
    public async Task<AuditReport> VerifyAsync(string matterId, string user, CancellationToken ct)
    {
        await OpenAsync(matterId, user, ct);
        var log = await store.LogAsync(matterId, ct);
        var previous = MatterStore.GenesisHash;
        long expected = 1;
        foreach (var op in log)
        {
            if (op.Seq != expected || op.Hash != MatterStore.HashOf(previous, matterId, op.Seq, op.Author, op.ReceivedAt, op.Body))
            {
                return new AuditReport(log.Count, false, expected);
            }

            previous = op.Hash;
            expected++;
        }

        return new AuditReport(log.Count, true, null);
    }

    private static StoredOp Seal(string matterId, long seq, string previousHash, string author, DateTimeOffset at, Op op)
    {
        var body = MatterStore.Serialise(op);
        return new StoredOp(seq, author, at, body, MatterStore.HashOf(previousHash, matterId, seq, author, at, body));
    }

    private async Task<(LiveMatter Live, Participant Me)> OpenAsync(string matterId, string user, CancellationToken ct)
    {
        if (!_live.TryGetValue(matterId, out var live))
        {
            await _loading.WaitAsync(ct);
            try
            {
                if (!_live.TryGetValue(matterId, out live))
                {
                    live = await LoadAsync(matterId, ct);
                    _live[matterId] = live;
                }
            }
            finally
            {
                _loading.Release();
            }
        }

        // The same answer for "no such contract" and "not yours", so ids cannot be probed.
        var me = live.Matter.Participants.FirstOrDefault(p => p.User == user) ?? throw NoSuchMatter(matterId);
        return (live, me);
    }

    private async Task<LiveMatter> LoadAsync(string matterId, CancellationToken ct)
    {
        var started = clock.GetTimestamp();
        var matter = await store.FindAsync(matterId, ct) ?? throw NoSuchMatter(matterId);
        var live = new LiveMatter(matter);
        foreach (var stored in await store.LogAsync(matterId, ct))
        {
            live.Add(stored.Read(), stored);
        }

        var elapsed = clock.GetElapsedTime(started).TotalMilliseconds;
        LogLoaded(matterId, live.LastSeq, elapsed);
        return live;
    }

    private static async Task<T> LockedAsync<T>(LiveMatter live, Func<Task<T>> work, CancellationToken ct)
    {
        await live.Gate.WaitAsync(ct);
        try
        {
            return live.Abandoned
                ? throw new BusyException("The contract is being reloaded. Try again.")
                : await work();
        }
        finally
        {
            live.Gate.Release();
        }
    }

    private static NotFoundException NoSuchMatter(string id) => new($"There is no contract {id}.");

    public void Dispose()
    {
        foreach (var live in _live.Values)
        {
            live.Dispose();
        }

        _loading.Dispose();
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Created contract {MatterId} with {Count} participants")]
    private partial void LogCreated(string matterId, int count);

    [LoggerMessage(Level = LogLevel.Information, Message = "Loaded contract {MatterId}: {Operations} operations in {Elapsed:F1} ms")]
    private partial void LogLoaded(string matterId, long operations, double elapsed);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Refused an operation on {MatterId} from replica {Replica}: {Reason}, {Detail}")]
    private partial void LogRefused(string matterId, int replica, RefusalReason reason, string detail);
}
