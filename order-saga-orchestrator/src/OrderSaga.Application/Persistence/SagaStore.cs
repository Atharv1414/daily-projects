using System.Data.Common;
using System.Text.Json;
using Microsoft.Data.Sqlite;
using OrderSaga.Domain;

namespace OrderSaga.Application.Persistence;

/// <summary>A saga row: the state machine's state plus the order it carries and bookkeeping.</summary>
public sealed record SagaRecord(
    SagaState State,
    string IdempotencyKey,
    string CustomerId,
    Order Order,
    DateTimeOffset CreatedAt,
    DateTimeOffset UpdatedAt,
    DateTimeOffset? FinishedAt,
    string? LeaseOwner);

public sealed record TimelineEntry(long Seq, DateTimeOffset At, string Action, int Attempt, string? Outcome, string Decision, string? Detail, string? Worker, double? DurationMs);

public sealed record StatusCount(SagaStatus Status, int Count);

/// <summary>Persistence for sagas. Every write that matters is a single conditional UPDATE, so races are decided by SQLite.</summary>
public sealed class SagaStore(Database database)
{
    internal static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    private const string Columns = "id, status, step_index, attempt, next_attempt_at, cancel_requested, failure_reason, data_json, version, idempotency_key, customer_id, order_json, created_at, updated_at, finished_at, lease_owner";

    public Database Database { get; } = database;

    public async Task<IReadOnlyDictionary<string, long>> CatalogueAsync(CancellationToken ct = default)
    {
        await using var connection = await Database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "SELECT sku, price_pence FROM products";
        var result = new Dictionary<string, long>(StringComparer.Ordinal);
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        while (await reader.ReadAsync(ct))
        {
            result[reader.GetString(0)] = reader.GetInt64(1);
        }

        return result;
    }

    /// <summary>
    /// Inserts a new saga, or returns the existing one with the same idempotency key. The bool is true when this call
    /// created it. Re-using a key with a different request body is a client bug and raises a conflict.
    /// </summary>
    public async Task<(SagaRecord Record, bool Created)> CreateAsync(string idempotencyKey, string requestHash, Order order, SagaState state, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(order);
        ArgumentNullException.ThrowIfNull(state);
        await using var connection = await Database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            INSERT INTO sagas (id, idempotency_key, request_hash, customer_id, order_json, total_pence, status, step_index, attempt,
                               next_attempt_at, cancel_requested, data_json, version, created_at, updated_at)
            VALUES ($id, $key, $hash, $customer, $order, $total, $status, $step, 0, $next, 0, '{}', 0, $now, $now)
            ON CONFLICT (idempotency_key) DO NOTHING
            """;
        var now = state.NextAttemptAt.ToUnixTimeMilliseconds();
        cmd.Parameters.AddWithValue("$id", state.Id.ToString());
        cmd.Parameters.AddWithValue("$key", idempotencyKey);
        cmd.Parameters.AddWithValue("$hash", requestHash);
        cmd.Parameters.AddWithValue("$customer", order.CustomerId);
        cmd.Parameters.AddWithValue("$order", JsonSerializer.Serialize(order, Json));
        cmd.Parameters.AddWithValue("$total", order.TotalPence);
        cmd.Parameters.AddWithValue("$status", state.Status.ToString());
        cmd.Parameters.AddWithValue("$step", state.StepIndex);
        cmd.Parameters.AddWithValue("$next", now);
        cmd.Parameters.AddWithValue("$now", now);
        var created = await cmd.ExecuteNonQueryAsync(ct) == 1;
        if (created)
        {
            await AppendEventAsync(connection, null, new SagaEvent(state.Id, state.NextAttemptAt, "Start", 0, null, "run ReserveStock", $"total £{order.TotalPence / 100m:0.00}"), null, null, ct);
        }

        await using var existing = connection.CreateCommand();
        existing.CommandText = $"SELECT {Columns}, request_hash FROM sagas WHERE idempotency_key = $key";
        existing.Parameters.AddWithValue("$key", idempotencyKey);
        await using var reader = await existing.ExecuteReaderAsync(ct);
        await reader.ReadAsync(ct);
        if (!created && reader.GetString(16) != requestHash)
        {
            throw new OrderSagaException(ErrorKind.Conflict, "This Idempotency-Key was already used for a different order.");
        }

        return (Read(reader), created);
    }

    public async Task<SagaRecord?> GetAsync(Guid id, CancellationToken ct = default)
    {
        await using var connection = await Database.OpenAsync(ct);
        return await GetAsync(connection, id, ct);
    }

    /// <summary>
    /// Leases up to <paramref name="limit"/> due sagas to <paramref name="worker"/> in one statement. A saga whose lease
    /// has expired is due again, which is how work held by a crashed worker is recovered.
    /// </summary>
    public async Task<IReadOnlyList<SagaRecord>> ClaimDueAsync(string worker, DateTimeOffset now, TimeSpan lease, int limit, CancellationToken ct = default)
    {
        await using var connection = await Database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = $"""
            UPDATE sagas SET lease_owner = $worker, lease_until = $until
            WHERE id IN (
                SELECT id FROM sagas
                WHERE status IN ('Running', 'Compensating') AND next_attempt_at <= $now
                  AND (lease_until IS NULL OR lease_until < $now)
                ORDER BY next_attempt_at
                LIMIT $limit)
            RETURNING {Columns}
            """;
        cmd.Parameters.AddWithValue("$worker", worker);
        cmd.Parameters.AddWithValue("$now", now.ToUnixTimeMilliseconds());
        cmd.Parameters.AddWithValue("$until", (now + lease).ToUnixTimeMilliseconds());
        cmd.Parameters.AddWithValue("$limit", limit);
        var claimed = new List<SagaRecord>();
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        while (await reader.ReadAsync(ct))
        {
            claimed.Add(Read(reader));
        }

        return claimed;
    }

    /// <summary>
    /// Writes a transition and its timeline entry atomically, and releases the lease. Fenced on the lease owner: if
    /// another worker has taken the saga over, nothing is written and false is returned. The cancel flag is never
    /// written here, so a cancellation that arrives mid-step is not lost.
    /// </summary>
    public async Task<bool> SaveAsync(string worker, Transition transition, double? durationMs, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(transition);
        var s = transition.State;
        await using var connection = await Database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = """
            UPDATE sagas SET status = $status, step_index = $step, attempt = $attempt, next_attempt_at = $next,
                failure_reason = $reason, data_json = $data, version = version + 1, updated_at = $at,
                finished_at = CASE WHEN $status IN ('Completed', 'Compensated') THEN $at ELSE finished_at END,
                lease_owner = NULL, lease_until = NULL
            WHERE id = $id AND lease_owner = $worker
            """;
        Bind(cmd, s, transition.Event.At);
        cmd.Parameters.AddWithValue("$worker", worker);
        if (await cmd.ExecuteNonQueryAsync(ct) != 1)
        {
            return false;
        }

        await AppendEventAsync(connection, tx, transition.Event, worker, durationMs, ct);
        await tx.CommitAsync(ct);
        return true;
    }

    /// <summary>Gives a claimed saga back untouched (used on shutdown so another worker need not wait for the lease).</summary>
    public async Task ReleaseAsync(string worker, Guid id, CancellationToken ct = default)
    {
        await using var connection = await Database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "UPDATE sagas SET lease_owner = NULL, lease_until = NULL WHERE id = $id AND lease_owner = $worker";
        cmd.Parameters.AddWithValue("$id", id.ToString());
        cmd.Parameters.AddWithValue("$worker", worker);
        await cmd.ExecuteNonQueryAsync(ct);
    }

    /// <summary>Flags a cancellation if the saga is still in its cancellable window. Returns false if it is not.</summary>
    public async Task<bool> RequestCancelAsync(Guid id, int pivotIndex, DateTimeOffset now, CancellationToken ct = default)
    {
        await using var connection = await Database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            UPDATE sagas SET cancel_requested = 1, next_attempt_at = MIN(next_attempt_at, $now), updated_at = $now
            WHERE id = $id AND status = 'Running' AND step_index < $pivot
            """;
        cmd.Parameters.AddWithValue("$id", id.ToString());
        cmd.Parameters.AddWithValue("$pivot", pivotIndex);
        cmd.Parameters.AddWithValue("$now", now.ToUnixTimeMilliseconds());
        var changed = await cmd.ExecuteNonQueryAsync(ct) == 1;
        if (changed)
        {
            await AppendEventAsync(connection, null, new SagaEvent(id, now, "CancelRequested", 0, null, "flagged", null), null, null, ct);
        }

        return changed;
    }

    /// <summary>Operator resume: only from Stuck, fenced on version so two operators cannot both resume.</summary>
    public async Task<bool> ResumeAsync(Transition transition, long expectedVersion, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(transition);
        await using var connection = await Database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = """
            UPDATE sagas SET status = $status, step_index = $step, attempt = $attempt, next_attempt_at = $next,
                failure_reason = $reason, data_json = $data, version = version + 1, updated_at = $at
            WHERE id = $id AND status = 'Stuck' AND version = $version
            """;
        Bind(cmd, transition.State, transition.Event.At);
        cmd.Parameters.AddWithValue("$version", expectedVersion);
        if (await cmd.ExecuteNonQueryAsync(ct) != 1)
        {
            return false;
        }

        await AppendEventAsync(connection, tx, transition.Event, null, null, ct);
        await tx.CommitAsync(ct);
        return true;
    }

    public async Task<IReadOnlyList<TimelineEntry>> TimelineAsync(Guid id, CancellationToken ct = default)
    {
        await using var connection = await Database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "SELECT seq, at, action, attempt, outcome, decision, detail, worker, duration_ms FROM saga_events WHERE saga_id = $id ORDER BY seq";
        cmd.Parameters.AddWithValue("$id", id.ToString());
        var entries = new List<TimelineEntry>();
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        while (await reader.ReadAsync(ct))
        {
            entries.Add(new TimelineEntry(
                reader.GetInt64(0),
                DateTimeOffset.FromUnixTimeMilliseconds(reader.GetInt64(1)),
                reader.GetString(2),
                reader.GetInt32(3),
                reader.IsDBNull(4) ? null : reader.GetString(4),
                reader.GetString(5),
                reader.IsDBNull(6) ? null : reader.GetString(6),
                reader.IsDBNull(7) ? null : reader.GetString(7),
                reader.IsDBNull(8) ? null : reader.GetDouble(8)));
        }

        return entries;
    }

    /// <summary>Keyset-paginated listing, newest first, optionally by status.</summary>
    public async Task<IReadOnlyList<SagaRecord>> ListAsync(SagaStatus? status, DateTimeOffset? before, int limit, CancellationToken ct = default)
    {
        await using var connection = await Database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = $"""
            SELECT {Columns} FROM sagas
            WHERE ($status IS NULL OR status = $status) AND ($before IS NULL OR created_at < $before)
            ORDER BY created_at DESC, id LIMIT $limit
            """;
        cmd.Parameters.AddWithValue("$status", (object?)status?.ToString() ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$before", (object?)before?.ToUnixTimeMilliseconds() ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$limit", limit);
        var list = new List<SagaRecord>();
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        while (await reader.ReadAsync(ct))
        {
            list.Add(Read(reader));
        }

        return list;
    }

    public async Task<IReadOnlyList<StatusCount>> CountsAsync(CancellationToken ct = default)
    {
        await using var connection = await Database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "SELECT status, COUNT(*) FROM sagas GROUP BY status ORDER BY status";
        var list = new List<StatusCount>();
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        while (await reader.ReadAsync(ct))
        {
            list.Add(new StatusCount(Enum.Parse<SagaStatus>(reader.GetString(0)), reader.GetInt32(1)));
        }

        return list;
    }

    /// <summary>Retries and lost-reply counts per action, for the ops view.</summary>
    public async Task<IReadOnlyList<(string Action, string Outcome, int Count)>> OutcomeCountsAsync(CancellationToken ct = default)
    {
        await using var connection = await Database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "SELECT action, outcome, COUNT(*) FROM saga_events WHERE outcome IS NOT NULL GROUP BY action, outcome ORDER BY action, outcome";
        var list = new List<(string, string, int)>();
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        while (await reader.ReadAsync(ct))
        {
            list.Add((reader.GetString(0), reader.GetString(1), reader.GetInt32(2)));
        }

        return list;
    }

    private static async Task<SagaRecord?> GetAsync(SqliteConnection connection, Guid id, CancellationToken ct)
    {
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = $"SELECT {Columns} FROM sagas WHERE id = $id";
        cmd.Parameters.AddWithValue("$id", id.ToString());
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        return await reader.ReadAsync(ct) ? Read(reader) : null;
    }

    private static void Bind(SqliteCommand cmd, SagaState s, DateTimeOffset at)
    {
        cmd.Parameters.AddWithValue("$id", s.Id.ToString());
        cmd.Parameters.AddWithValue("$status", s.Status.ToString());
        cmd.Parameters.AddWithValue("$step", s.StepIndex);
        cmd.Parameters.AddWithValue("$attempt", s.Attempt);
        cmd.Parameters.AddWithValue("$next", s.NextAttemptAt.ToUnixTimeMilliseconds());
        cmd.Parameters.AddWithValue("$reason", (object?)s.FailureReason ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$data", JsonSerializer.Serialize(s.Data, Json));
        cmd.Parameters.AddWithValue("$at", at.ToUnixTimeMilliseconds());
    }

    private static async Task AppendEventAsync(SqliteConnection connection, SqliteTransaction? tx, SagaEvent e, string? worker, double? durationMs, CancellationToken ct)
    {
        await using var cmd = connection.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = """
            INSERT INTO saga_events (saga_id, at, action, attempt, outcome, decision, detail, worker, duration_ms)
            VALUES ($id, $at, $action, $attempt, $outcome, $decision, $detail, $worker, $duration)
            """;
        cmd.Parameters.AddWithValue("$id", e.SagaId.ToString());
        cmd.Parameters.AddWithValue("$at", e.At.ToUnixTimeMilliseconds());
        cmd.Parameters.AddWithValue("$action", e.Action);
        cmd.Parameters.AddWithValue("$attempt", e.Attempt);
        cmd.Parameters.AddWithValue("$outcome", (object?)e.Outcome?.ToString() ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$decision", e.Decision);
        cmd.Parameters.AddWithValue("$detail", (object?)e.Detail ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$worker", (object?)worker ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$duration", (object?)durationMs ?? DBNull.Value);
        await cmd.ExecuteNonQueryAsync(ct);
    }

    private static SagaRecord Read(DbDataReader r)
    {
        var data = JsonSerializer.Deserialize<Dictionary<string, string>>(r.GetString(7), Json) ?? [];
        var state = new SagaState(
            Guid.Parse(r.GetString(0)),
            Enum.Parse<SagaStatus>(r.GetString(1)),
            r.GetInt32(2),
            r.GetInt32(3),
            DateTimeOffset.FromUnixTimeMilliseconds(r.GetInt64(4)),
            r.GetInt64(5) == 1,
            r.IsDBNull(6) ? null : r.GetString(6),
            new Dictionary<string, string>(data, StringComparer.Ordinal),
            r.GetInt64(8));
        return new SagaRecord(
            state,
            r.GetString(9),
            r.GetString(10),
            JsonSerializer.Deserialize<Order>(r.GetString(11), Json)!,
            DateTimeOffset.FromUnixTimeMilliseconds(r.GetInt64(12)),
            DateTimeOffset.FromUnixTimeMilliseconds(r.GetInt64(13)),
            r.IsDBNull(14) ? null : DateTimeOffset.FromUnixTimeMilliseconds(r.GetInt64(14)),
            r.IsDBNull(15) ? null : r.GetString(15));
    }
}
