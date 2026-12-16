using Redline.Core.Crdt;
using Redline.Server.Persistence;

namespace Redline.Server.Matters;

/// <summary>
/// One contract held in memory: the merged document, the log it was built from and the lock that
/// makes "check, store, apply" a single step. Only <see cref="MatterService"/> touches it.
/// </summary>
internal sealed class LiveMatter(Matter matter) : IDisposable
{
    private readonly List<Op> _log = [];
    private readonly Dictionary<OpId, Op> _byId = [];

    public SemaphoreSlim Gate { get; } = new(1, 1);

    public Matter Matter { get; } = matter;

    public ContractDocument Document { get; } = new();

    public IReadOnlyList<Op> Log => _log;

    public long LastSeq => _log.Count;

    public string LastHash { get; private set; } = MatterStore.GenesisHash;

    public void Add(Op op, StoredOp stored)
    {
        if (Document.Apply(op) != ApplyResult.Applied)
        {
            throw new InvalidDataException($"Operation {op.Id} does not follow from the log before it.");
        }

        _log.Add(op);
        _byId[op.Id] = op;
        LastHash = stored.Hash;
    }

    /// <summary>The stored operation that starts at an id, if there is one.</summary>
    public Op? Stored(OpId id) => _byId.GetValueOrDefault(id);

    /// <summary>Everything a replica with this version vector has not seen, in log order.</summary>
    public IReadOnlyList<Op> Since(VersionVector seen) => _log.FindAll(op => !seen.Contains(op.Id));

    /// <summary>True once memory and disk may disagree. Requests already queued on the lock must not use it.</summary>
    public bool Abandoned { get; private set; }

    public void Abandon() => Abandoned = true;

    public void Dispose() => Gate.Dispose();
}
