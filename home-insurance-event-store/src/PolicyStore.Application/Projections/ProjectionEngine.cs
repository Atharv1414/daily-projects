using System.Diagnostics;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using PolicyStore.Application.Serialization;
using PolicyStore.EventStore;

namespace PolicyStore.Application.Projections;

public sealed record ProjectionStatus(string Name, long Position, long Head, long Lag);

/// <summary>
/// Catch-up subscription for each projection: read the log after the projection's checkpoint in batches, apply
/// each batch and move the checkpoint in one transaction. Projections advance independently, so rebuilding one
/// never blocks the others.
/// </summary>
public sealed partial class ProjectionEngine(
    SqliteDatabase database,
    SqliteEventStore store,
    EventSerializer serializer,
    IEnumerable<IProjection> projections,
    TimeProvider clock,
    IOptions<PolicyStoreOptions> options,
    ILogger<ProjectionEngine> logger) : IDisposable
{
    private readonly IReadOnlyList<IProjection> _projections = [.. projections];
    private readonly SemaphoreSlim _gate = new(1, 1);

    public void Dispose() => _gate.Dispose();

    public IReadOnlyList<string> Names => [.. _projections.Select(p => p.Name)];

    /// <summary>Brings every projection up to the head of the log. Returns the number of events applied.</summary>
    public async Task<int> CatchUpAsync(CancellationToken ct = default)
    {
        await _gate.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            var applied = 0;
            foreach (var projection in _projections)
            {
                applied += await CatchUpOneAsync(projection, ct).ConfigureAwait(false);
            }

            return applied;
        }
        finally
        {
            _gate.Release();
        }
    }

    /// <summary>Empties a projection and replays the whole log into it.</summary>
    public async Task<int> RebuildAsync(string name, CancellationToken ct = default)
    {
        var projection = _projections.FirstOrDefault(p => string.Equals(p.Name, name, StringComparison.Ordinal))
            ?? throw new KeyNotFoundException($"No projection called '{name}'.");
        await _gate.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            var sw = Stopwatch.StartNew();
            await using (var connection = await database.OpenAsync(ct).ConfigureAwait(false))
            await using (var tx = connection.BeginTransaction(deferred: false))
            {
                await projection.ResetAsync(connection, tx, ct).ConfigureAwait(false);
                await SetCheckpointAsync(connection, tx, projection.Name, 0, ct).ConfigureAwait(false);
                await tx.CommitAsync(ct).ConfigureAwait(false);
            }

            var count = await CatchUpOneAsync(projection, ct).ConfigureAwait(false);
            LogRebuilt(logger, name, count, sw.ElapsedMilliseconds);
            return count;
        }
        finally
        {
            _gate.Release();
        }
    }

    public async Task<IReadOnlyList<ProjectionStatus>> StatusAsync(CancellationToken ct = default)
    {
        var head = await store.HeadPositionAsync(ct).ConfigureAwait(false);
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        var list = new List<ProjectionStatus>();
        foreach (var p in _projections)
        {
            var position = await CheckpointAsync(connection, null, p.Name, ct).ConfigureAwait(false);
            list.Add(new ProjectionStatus(p.Name, position, head, head - position));
        }

        return list;
    }

    /// <summary>Read-your-writes: waits until every projection has applied <paramref name="position"/>.</summary>
    public async Task<bool> WaitForAsync(long position, TimeSpan timeout, CancellationToken ct = default)
    {
        var deadline = clock.GetUtcNow() + timeout;
        while (true)
        {
            var statuses = await StatusAsync(ct).ConfigureAwait(false);
            if (statuses.All(s => s.Position >= position))
            {
                return true;
            }

            if (clock.GetUtcNow() >= deadline)
            {
                return false;
            }

            await Task.Delay(TimeSpan.FromMilliseconds(15), ct).ConfigureAwait(false);
        }
    }

    private async Task<int> CatchUpOneAsync(IProjection projection, CancellationToken ct)
    {
        var applied = 0;
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        var position = await CheckpointAsync(connection, null, projection.Name, ct).ConfigureAwait(false);
        while (true)
        {
            var batch = await store.ReadAllAsync(position, options.Value.ProjectionBatchSize, ct).ConfigureAwait(false);
            if (batch.Count == 0)
            {
                return applied;
            }

            await using var tx = connection.BeginTransaction(deferred: false);
            foreach (var stored in batch)
            {
                await projection.ApplyAsync(stored, serializer.Deserialize(stored), connection, tx, ct).ConfigureAwait(false);
            }

            position = batch[^1].Position;
            await SetCheckpointAsync(connection, tx, projection.Name, position, ct).ConfigureAwait(false);
            await tx.CommitAsync(ct).ConfigureAwait(false);
            applied += batch.Count;
        }
    }

    private static async Task<long> CheckpointAsync(SqliteConnection connection, SqliteTransaction? tx, string name, CancellationToken ct)
    {
        await using var query = connection.Command("SELECT position FROM projection_checkpoints WHERE name = $n", tx).With("$n", name);
        return await query.ExecuteScalarAsync(ct).ConfigureAwait(false) is long p ? p : 0;
    }

    private async Task SetCheckpointAsync(SqliteConnection connection, SqliteTransaction tx, string name, long position, CancellationToken ct)
    {
        await using var upsert = connection.Command(
            "INSERT INTO projection_checkpoints VALUES ($n, $p, $t) ON CONFLICT (name) DO UPDATE SET position = excluded.position, updated_at = excluded.updated_at", tx)
            .With("$n", name).With("$p", position).With("$t", Iso.Write(clock.GetUtcNow()));
        await upsert.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Rebuilt projection {Name} from {Count} events in {Milliseconds} ms")]
    private static partial void LogRebuilt(ILogger logger, string name, int count, long milliseconds);
}
