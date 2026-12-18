using System.Globalization;
using System.Text.Json;
using Microsoft.Data.Sqlite;
using OrderSaga.Application.Persistence;
using OrderSaga.Domain;

namespace OrderSaga.Application.Participants;

/// <summary>What the orchestrator hands a participant on every try. The key is the same for every retry of a step.</summary>
public sealed record StepRequest(Guid SagaId, string IdempotencyKey, int Attempt, Order Order, IReadOnlyDictionary<string, string> Data);

/// <summary>A downstream service. Calls may throw (timeouts, lost replies); the executor maps exceptions to outcomes.</summary>
public interface IParticipant
{
    string Name { get; }

    Task<StepOutcome> ExecuteAsync(StepName stepName, StepRequest request, CancellationToken ct);

    Task<StepOutcome> CompensateAsync(StepName stepName, StepRequest request, CancellationToken ct);
}

/// <summary>The participant lost its reply after doing the work: the worst case a saga has to survive.</summary>
public sealed class LostReplyException(string message) : Exception(message);

/// <summary>A transient error the participant reports (an HTTP 503).</summary>
public sealed class ServiceUnavailableException(string message) : Exception(message);

/// <summary>
/// Shared plumbing for the simulated services: idempotency records written in the same transaction as the effect,
/// and seeded fault injection applied before the work (a 503) or after the commit (a lost reply).
/// </summary>
public abstract class SimulatedParticipant(Database database, FaultInjector faults) : IParticipant
{
    public abstract string Name { get; }

    protected Database Database { get; } = database;

    public Task<StepOutcome> ExecuteAsync(StepName stepName, StepRequest request, CancellationToken ct) =>
        RunAsync(stepName, request, request.IdempotencyKey, compensation: false, ct);

    public Task<StepOutcome> CompensateAsync(StepName stepName, StepRequest request, CancellationToken ct) =>
        RunAsync(stepName, request, request.IdempotencyKey + ":undo", compensation: true, ct);

    protected abstract Task<StepOutcome> ApplyAsync(StepName stepName, StepRequest request, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct);

    protected abstract Task<StepOutcome> UndoAsync(StepName stepName, StepRequest request, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct);

    private async Task<StepOutcome> RunAsync(StepName stepName, StepRequest request, string key, bool compensation, CancellationToken ct)
    {
        var fault = faults.Decide(Name, key, request.Attempt);
        if (fault.Latency > TimeSpan.Zero)
        {
            await Task.Delay(fault.Latency, ct);
        }

        if (fault.Unavailable)
        {
            throw new ServiceUnavailableException($"{Name} returned 503");
        }

        await using var connection = await Database.OpenAsync(ct);

        // BEGIN IMMEDIATE takes the write lock up front, so two concurrent tries with the same key serialise here
        // rather than both reading "no record" and both applying.
        await using var tx = connection.BeginTransaction(deferred: false);
        var previous = await FindAsync(connection, tx, key, ct);
        StepOutcome outcome;
        if (previous is not null)
        {
            outcome = previous;
        }
        else
        {
            outcome = compensation
                ? await UndoAsync(stepName, request, connection, tx, ct)
                : await ApplyAsync(stepName, request, connection, tx, ct);

            // Only definite answers are remembered. A transient refusal must be re-evaluated next time.
            if (outcome.Kind is OutcomeKind.Succeeded or OutcomeKind.Permanent)
            {
                await RecordAsync(connection, tx, key, outcome, ct);
            }
        }

        await tx.CommitAsync(ct);
        if (fault.LoseReply)
        {
            throw new LostReplyException($"{Name} committed but the reply was lost");
        }

        return outcome;
    }

    private static async Task<StepOutcome?> FindAsync(SqliteConnection c, SqliteTransaction tx, string key, CancellationToken ct)
    {
        await using var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = "SELECT outcome, reason, data_json FROM participant_requests WHERE idempotency_key = $k";
        cmd.Parameters.AddWithValue("$k", key);
        await using var r = await cmd.ExecuteReaderAsync(ct);
        if (!await r.ReadAsync(ct))
        {
            return null;
        }

        var data = JsonSerializer.Deserialize<Dictionary<string, string>>(r.GetString(2), SagaStore.Json);
        return new StepOutcome(Enum.Parse<OutcomeKind>(r.GetString(0)), r.IsDBNull(1) ? null : r.GetString(1), data);
    }

    private async Task RecordAsync(SqliteConnection c, SqliteTransaction tx, string key, StepOutcome outcome, CancellationToken ct)
    {
        await using var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = "INSERT INTO participant_requests (idempotency_key, participant, outcome, reason, data_json, at) VALUES ($k, $p, $o, $r, $d, $at)";
        cmd.Parameters.AddWithValue("$k", key);
        cmd.Parameters.AddWithValue("$p", Name);
        cmd.Parameters.AddWithValue("$o", outcome.Kind.ToString());
        cmd.Parameters.AddWithValue("$r", (object?)outcome.Reason ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$d", JsonSerializer.Serialize(outcome.Data ?? new Dictionary<string, string>(), SagaStore.Json));
        cmd.Parameters.AddWithValue("$at", DateTimeOffset.UtcNow.ToUnixTimeMilliseconds());
        await cmd.ExecuteNonQueryAsync(ct);
    }

    protected static async Task<long> ScalarAsync(SqliteConnection c, SqliteTransaction tx, string sql, CancellationToken ct, params (string Name, object Value)[] args)
    {
        await using var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        foreach (var (name, value) in args)
        {
            cmd.Parameters.AddWithValue(name, value);
        }

        var result = await cmd.ExecuteScalarAsync(ct);
        return result is null or DBNull ? 0 : Convert.ToInt64(result, CultureInfo.InvariantCulture);
    }

    protected static async Task<int> ExecAsync(SqliteConnection c, SqliteTransaction tx, string sql, CancellationToken ct, params (string Name, object Value)[] args)
    {
        await using var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        foreach (var (name, value) in args)
        {
            cmd.Parameters.AddWithValue(name, value);
        }

        return await cmd.ExecuteNonQueryAsync(ct);
    }

    protected static Dictionary<string, string> One(string key, string value) => new(StringComparer.Ordinal) { [key] = value };
}

/// <summary>Holds stock against an order, then either releases it or commits it (decrements on-hand) after payment.</summary>
public sealed class InventoryService(Database database, FaultInjector faults) : SimulatedParticipant(database, faults)
{
    public override string Name => "inventory";

    protected override async Task<StepOutcome> ApplyAsync(StepName stepName, StepRequest request, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        var c = connection;
        var saga = request.SagaId.ToString();
        if (stepName == StepName.CommitStock)
        {
            foreach (var line in request.Order.Lines)
            {
                await ExecAsync(c, tx, "UPDATE stock SET on_hand = on_hand - $q, reserved = reserved - $q WHERE sku = $s", ct, ("$q", line.Quantity), ("$s", line.Sku));
            }

            await ExecAsync(c, tx, "UPDATE reservations SET status = 'Committed' WHERE saga_id = $id AND status = 'Held'", ct, ("$id", saga));
            return StepOutcome.Ok();
        }

        foreach (var line in request.Order.Lines)
        {
            var free = await ScalarAsync(c, tx, "SELECT on_hand - reserved FROM stock WHERE sku = $s", ct, ("$s", line.Sku));
            if (free < line.Quantity)
            {
                return StepOutcome.Permanent($"Only {Math.Max(free, 0)} of {line.Sku} available");
            }
        }

        foreach (var line in request.Order.Lines)
        {
            await ExecAsync(c, tx, "UPDATE stock SET reserved = reserved + $q WHERE sku = $s", ct, ("$q", line.Quantity), ("$s", line.Sku));
            await ExecAsync(
                c,
                tx,
                "INSERT INTO reservations (id, saga_id, sku, quantity, status) VALUES ($id, $saga, $s, $q, 'Held')",
                ct,
                ("$id", Guid.NewGuid().ToString()),
                ("$saga", saga),
                ("$s", line.Sku),
                ("$q", line.Quantity));
        }

        return StepOutcome.Ok(One("reservedLines", request.Order.Lines.Count.ToString(CultureInfo.InvariantCulture)));
    }

    protected override async Task<StepOutcome> UndoAsync(StepName stepName, StepRequest request, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        var c = connection;
        // Release whatever is held for this saga; releasing nothing is a valid (idempotent) undo.
        await ExecAsync(
            c,
            tx,
            """
            UPDATE stock SET reserved = reserved - (
                SELECT COALESCE(SUM(quantity), 0) FROM reservations r WHERE r.saga_id = $id AND r.sku = stock.sku AND r.status = 'Held')
            WHERE sku IN (SELECT sku FROM reservations WHERE saga_id = $id AND status = 'Held')
            """,
            ct,
            ("$id", request.SagaId.ToString()));
        await ExecAsync(c, tx, "UPDATE reservations SET status = 'Released' WHERE saga_id = $id AND status = 'Held'", ct, ("$id", request.SagaId.ToString()));
        return StepOutcome.Ok();
    }
}

/// <summary>Authorise, then capture or void. Declines are permanent; a fraud ceiling of £2,500 per order.</summary>
public sealed class PaymentService(Database database, FaultInjector faults) : SimulatedParticipant(database, faults)
{
    public const long FraudCeilingPence = 250_000;

    public override string Name => "payments";

    protected override async Task<StepOutcome> ApplyAsync(StepName stepName, StepRequest request, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        var c = connection;
        var saga = request.SagaId.ToString();
        if (stepName == StepName.CapturePayment)
        {
            var changed = await ExecAsync(c, tx, "UPDATE payments SET status = 'Captured', captured_at = $at WHERE saga_id = $id AND status = 'Authorised'", ct, ("$id", saga), ("$at", DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()));
            if (changed == 1)
            {
                return StepOutcome.Ok();
            }

            var captured = await ScalarAsync(c, tx, "SELECT COUNT(*) FROM payments WHERE saga_id = $id AND status = 'Captured'", ct, ("$id", saga));
            return captured == 1 ? StepOutcome.Ok() : StepOutcome.Permanent("No live authorisation to capture");
        }

        if (request.Order.PaymentToken.Contains("declined", StringComparison.Ordinal))
        {
            return StepOutcome.Permanent("Card declined by issuer");
        }

        if (request.Order.TotalPence > FraudCeilingPence)
        {
            return StepOutcome.Permanent("Over the £2,500 single-order fraud ceiling");
        }

        var id = "pay_" + Guid.NewGuid().ToString("N")[..12];
        await ExecAsync(c, tx, "INSERT INTO payments (id, saga_id, amount_pence, status) VALUES ($p, $id, $amt, 'Authorised')", ct, ("$p", id), ("$id", saga), ("$amt", request.Order.TotalPence));
        return StepOutcome.Ok(One("paymentId", id));
    }

    protected override async Task<StepOutcome> UndoAsync(StepName stepName, StepRequest request, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        var c = connection;
        var saga = request.SagaId.ToString();
        var captured = await ScalarAsync(c, tx, "SELECT COUNT(*) FROM payments WHERE saga_id = $id AND status = 'Captured'", ct, ("$id", saga));
        if (captured > 0)
        {
            return StepOutcome.Permanent("Payment already captured: needs a refund, not a void");
        }

        await ExecAsync(c, tx, "UPDATE payments SET status = 'Voided' WHERE saga_id = $id AND status = 'Authorised'", ct, ("$id", saga));
        return StepOutcome.Ok();
    }
}

/// <summary>Books next-day delivery. Some postcode areas are outside the carrier's network: a permanent refusal.</summary>
public sealed class CourierService(Database database, FaultInjector faults) : SimulatedParticipant(database, faults)
{
    /// <summary>Northern Ireland, the Western Isles, Orkney and Shetland: not served by this carrier.</summary>
    public static readonly IReadOnlySet<string> UnservedAreas = new HashSet<string>(StringComparer.Ordinal) { "BT", "HS", "KW", "ZE" };

    public override string Name => "courier";

    protected override async Task<StepOutcome> ApplyAsync(StepName stepName, StepRequest request, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        var c = connection;
        var area = OrderPricing.Area(request.Order.DeliveryPostcode);
        if (UnservedAreas.Contains(area))
        {
            return StepOutcome.Permanent($"No courier service to {area} postcodes");
        }

        var id = "shp_" + Guid.NewGuid().ToString("N")[..12];
        var service = request.Order.Lines.Sum(l => l.Quantity) > 6 ? "two-man" : "parcel";
        await ExecAsync(c, tx, "INSERT INTO shipments (id, saga_id, postcode, service, status) VALUES ($s, $id, $pc, $svc, 'Booked')", ct, ("$s", id), ("$id", request.SagaId.ToString()), ("$pc", request.Order.DeliveryPostcode), ("$svc", service));
        return StepOutcome.Ok(One("shipmentId", id));
    }

    protected override async Task<StepOutcome> UndoAsync(StepName stepName, StepRequest request, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        var c = connection;
        await ExecAsync(c, tx, "UPDATE shipments SET status = 'Cancelled' WHERE saga_id = $id AND status = 'Booked'", ct, ("$id", request.SagaId.ToString()));
        return StepOutcome.Ok();
    }
}

/// <summary>Sends the order confirmation email. Retriable only: there is nothing to undo.</summary>
public sealed class NotificationService(Database database, FaultInjector faults) : SimulatedParticipant(database, faults)
{
    public override string Name => "notifications";

    protected override async Task<StepOutcome> ApplyAsync(StepName stepName, StepRequest request, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        var c = connection;
        await ExecAsync(c, tx, "INSERT INTO emails (saga_id, customer_id, template, at) VALUES ($id, $c, 'order-confirmed', $at)", ct, ("$id", request.SagaId.ToString()), ("$c", request.Order.CustomerId), ("$at", DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()));
        return StepOutcome.Ok();
    }

    protected override Task<StepOutcome> UndoAsync(StepName stepName, StepRequest request, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct) =>
        Task.FromResult(StepOutcome.Permanent("An email cannot be unsent"));
}
