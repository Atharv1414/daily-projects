using System.Runtime.CompilerServices;
using System.Text.Json;
using Microsoft.Data.Sqlite;

namespace PolicyStore.EventStore;

/// <summary>
/// An append-only event store on SQLite. Appends take the write lock up front (BEGIN IMMEDIATE), check the
/// stream's head version, write the events and the idempotency record, and commit together.
/// </summary>
public sealed class SqliteEventStore(SqliteDatabase database, TimeProvider clock)
{
    private static readonly JsonSerializerOptions MetadataJson = new(JsonSerializerDefaults.Web);

    /// <summary>Raised after a successful (non-duplicate) append, with the last global position written.</summary>
    public event Action<long>? Appended;

    public async Task<AppendResult> AppendAsync(
        string streamId,
        int expectedVersion,
        IReadOnlyList<EventData> events,
        EventMetadata metadata,
        CancellationToken ct = default)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(streamId);
        ArgumentNullException.ThrowIfNull(events);
        ArgumentNullException.ThrowIfNull(metadata);
        if (events.Count == 0)
        {
            throw new ArgumentException("Nothing to append.", nameof(events));
        }

        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var tx = connection.BeginTransaction(deferred: false);

        if (metadata.CommandId is not null)
        {
            var previous = await FindProcessedAsync(connection, tx, metadata.CommandId, ct).ConfigureAwait(false);
            if (previous is not null)
            {
                return string.Equals(previous.Value.StreamId, streamId, StringComparison.Ordinal)
                    ? previous.Value.Result
                    : throw new IdempotencyKeyReusedException(metadata.CommandId);
            }
        }

        var current = await HeadVersionAsync(connection, tx, streamId, ct).ConfigureAwait(false);
        if (expectedVersion != ExpectedVersion.Any && current != expectedVersion)
        {
            throw new ConcurrencyException(streamId, expectedVersion, current);
        }

        var now = Iso.Write(clock.GetUtcNow());
        var meta = JsonSerializer.Serialize(metadata, MetadataJson);
        var version = current;
        long position = 0;
        await using (var insert = connection.Command(
            """
            INSERT INTO events (stream_id, stream_version, event_type, schema_version, payload, metadata, recorded_at)
            VALUES ($s, $v, $t, $sv, $p, $m, $r) RETURNING global_position
            """, tx))
        {
            var pVersion = insert.Parameters.Add("$v", SqliteType.Integer);
            var pType = insert.Parameters.Add("$t", SqliteType.Text);
            var pSchema = insert.Parameters.Add("$sv", SqliteType.Integer);
            var pPayload = insert.Parameters.Add("$p", SqliteType.Text);
            insert.With("$s", streamId).With("$m", meta).With("$r", now);
            foreach (var e in events)
            {
                version++;
                pVersion.Value = version;
                pType.Value = e.Type;
                pSchema.Value = e.SchemaVersion;
                pPayload.Value = e.Payload;
                position = (long)(await insert.ExecuteScalarAsync(ct).ConfigureAwait(false))!;
            }
        }

        await using (var upsert = connection.Command(
            """
            INSERT INTO streams (stream_id, version, created_at, updated_at) VALUES ($s, $v, $t, $t)
            ON CONFLICT (stream_id) DO UPDATE SET version = excluded.version, updated_at = excluded.updated_at
            """, tx).With("$s", streamId).With("$v", version).With("$t", now))
        {
            await upsert.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
        }

        var result = new AppendResult(current + 1, version, position, Duplicate: false);
        if (metadata.CommandId is not null)
        {
            await using var record = connection.Command(
                "INSERT INTO processed_commands VALUES ($c, $s, $f, $l, $p, $t)", tx)
                .With("$c", metadata.CommandId).With("$s", streamId).With("$f", result.FirstVersion)
                .With("$l", result.NewVersion).With("$p", position).With("$t", now);
            await record.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
        }

        await tx.CommitAsync(ct).ConfigureAwait(false);
        Appended?.Invoke(position);
        return result;
    }

    /// <summary>Reads a stream in order, optionally from a version and only events recorded up to a time.</summary>
    public async IAsyncEnumerable<StoredEvent> ReadStreamAsync(
        string streamId,
        int afterVersion = 0,
        DateTimeOffset? recordedUpTo = null,
        [EnumeratorCancellation] CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var query = connection.Command(
            """
            SELECT global_position, stream_id, stream_version, event_type, schema_version, payload, metadata, recorded_at
            FROM events
            WHERE stream_id = $s AND stream_version > $v AND ($r IS NULL OR recorded_at <= $r)
            ORDER BY stream_version
            """).With("$s", streamId).With("$v", afterVersion).With("$r", recordedUpTo is null ? null : Iso.Write(recordedUpTo.Value));
        await using var reader = await query.ExecuteReaderAsync(ct).ConfigureAwait(false);
        while (await reader.ReadAsync(ct).ConfigureAwait(false))
        {
            yield return Map(reader);
        }
    }

    /// <summary>Reads the global log after a position: the feed every projection consumes.</summary>
    public async Task<IReadOnlyList<StoredEvent>> ReadAllAsync(long afterPosition, int batchSize, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var query = connection.Command(
            """
            SELECT global_position, stream_id, stream_version, event_type, schema_version, payload, metadata, recorded_at
            FROM events WHERE global_position > $p ORDER BY global_position LIMIT $n
            """).With("$p", afterPosition).With("$n", batchSize);
        await using var reader = await query.ExecuteReaderAsync(ct).ConfigureAwait(false);
        var list = new List<StoredEvent>();
        while (await reader.ReadAsync(ct).ConfigureAwait(false))
        {
            list.Add(Map(reader));
        }

        return list;
    }

    public async Task<long> HeadPositionAsync(CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var query = connection.Command("SELECT COALESCE(MAX(global_position), 0) FROM events");
        return (long)(await query.ExecuteScalarAsync(ct).ConfigureAwait(false))!;
    }

    public async Task<int> StreamVersionAsync(string streamId, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        return await HeadVersionAsync(connection, null, streamId, ct).ConfigureAwait(false);
    }

    /// <summary>The result of an earlier command with this idempotency key, if it ran.</summary>
    public async Task<(string StreamId, AppendResult Result)?> FindCommandAsync(string commandId, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var tx = connection.BeginTransaction(deferred: true);
        return await FindProcessedAsync(connection, tx, commandId, ct).ConfigureAwait(false);
    }

    public async Task SaveSnapshotAsync(Snapshot snapshot, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(snapshot);
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var upsert = connection.Command(
            """
            INSERT INTO snapshots VALUES ($s, $v, $sv, $st, $t)
            ON CONFLICT (stream_id) DO UPDATE SET stream_version = excluded.stream_version,
                schema_version = excluded.schema_version, state = excluded.state, taken_at = excluded.taken_at
            WHERE excluded.stream_version > snapshots.stream_version
            """).With("$s", snapshot.StreamId).With("$v", snapshot.Version).With("$sv", snapshot.SchemaVersion)
            .With("$st", snapshot.State).With("$t", Iso.Write(snapshot.TakenAt));
        await upsert.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }

    public async Task<Snapshot?> LoadSnapshotAsync(string streamId, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var query = connection.Command(
            "SELECT stream_id, stream_version, schema_version, state, taken_at FROM snapshots WHERE stream_id = $s").With("$s", streamId);
        await using var reader = await query.ExecuteReaderAsync(ct).ConfigureAwait(false);
        return await reader.ReadAsync(ct).ConfigureAwait(false)
            ? new Snapshot(reader.GetString(0), reader.GetInt32(1), reader.GetInt32(2), reader.GetString(3), Iso.Read(reader.GetString(4)))
            : null;
    }

    public async Task<int> DeleteSnapshotsAsync(CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using var delete = connection.Command("DELETE FROM snapshots");
        return await delete.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }

    private static async Task<int> HeadVersionAsync(SqliteConnection connection, SqliteTransaction? tx, string streamId, CancellationToken ct)
    {
        await using var query = connection.Command("SELECT version FROM streams WHERE stream_id = $s", tx).With("$s", streamId);
        var value = await query.ExecuteScalarAsync(ct).ConfigureAwait(false);
        return value is null ? 0 : Convert.ToInt32(value, System.Globalization.CultureInfo.InvariantCulture);
    }

    private static async Task<(string StreamId, AppendResult Result)?> FindProcessedAsync(
        SqliteConnection connection, SqliteTransaction tx, string commandId, CancellationToken ct)
    {
        await using var query = connection.Command(
            "SELECT stream_id, first_version, last_version, last_position FROM processed_commands WHERE command_id = $c", tx).With("$c", commandId);
        await using var reader = await query.ExecuteReaderAsync(ct).ConfigureAwait(false);
        return await reader.ReadAsync(ct).ConfigureAwait(false)
            ? (reader.GetString(0), new AppendResult(reader.GetInt32(1), reader.GetInt32(2), reader.GetInt64(3), Duplicate: true))
            : null;
    }

    private static StoredEvent Map(SqliteDataReader r) => new(
        r.GetInt64(0), r.GetString(1), r.GetInt32(2), r.GetString(3), r.GetInt32(4), r.GetString(5), r.GetString(6), Iso.Read(r.GetString(7)));
}
