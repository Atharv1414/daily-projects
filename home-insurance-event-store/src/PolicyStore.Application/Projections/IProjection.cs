using Microsoft.Data.Sqlite;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Application.Projections;

/// <summary>
/// A read model fed from the global event log. <see cref="ApplyAsync"/> runs inside the same transaction that
/// moves the checkpoint, so it must only touch its own tables and must be deterministic.
/// </summary>
public interface IProjection
{
    string Name { get; }

    Task ApplyAsync(StoredEvent stored, IPolicyEvent domainEvent, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct);

    /// <summary>Empties the projection's tables so it can be rebuilt from position 0.</summary>
    Task ResetAsync(SqliteConnection connection, SqliteTransaction tx, CancellationToken ct);
}
