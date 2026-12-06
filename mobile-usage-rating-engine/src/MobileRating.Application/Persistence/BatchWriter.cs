using Microsoft.Data.Sqlite;
using MobileRating.Domain;

namespace MobileRating.Application.Persistence;

/// <summary>
/// Prepared, reused INSERT statements for the hot path. Re-creating a command per row makes SQLite re-parse the SQL
/// every time; preparing once per transaction and only rebinding values roughly doubles ingestion throughput.
/// </summary>
internal sealed class BatchWriter : IAsyncDisposable
{
    private readonly SqliteCommand _usage;
    private readonly SqliteCommand _rated;

    public BatchWriter(SqliteConnection connection, SqliteTransaction tx)
    {
        _usage = Prepare(connection, tx, """
            INSERT INTO usage_events (source, event_id, msisdn, usage_type, started_at, started_ticks, quantity, called_number, country, cycle, received_at)
            VALUES ($s, $e, $m, $t, $at, $ticks, $q, $called, $country, $cycle, $now)
            ON CONFLICT (source, event_id) DO NOTHING
            """, "$s", "$e", "$m", "$t", "$at", "$ticks", "$q", "$called", "$country", "$cycle", "$now");
        _rated = Prepare(connection, tx, """
            INSERT INTO rated_events (source, event_id, msisdn, rated_cycle, bill_cycle, started_at, started_ticks, usage_type, category,
                quantity, from_allowance, chargeable, charge, pass_fee, outcome, note)
            VALUES ($s, $e, $m, $rc, $bc, $at, $ticks, $t, $cat, $q, $fa, $ch, $charge, $pass, $o, $note)
            """, "$s", "$e", "$m", "$rc", "$bc", "$at", "$ticks", "$t", "$cat", "$q", "$fa", "$ch", "$charge", "$pass", "$o", "$note");
    }

    /// <summary>Inserts a raw record; false when (source, event_id) already exists (a duplicate delivery).</summary>
    public async Task<bool> TryInsertUsageAsync(UsageEvent e, BillingCycle cycle, DateTimeOffset now, CancellationToken ct)
    {
        Bind(_usage, e.Source, e.EventId, e.Msisdn, e.Type.ToString(), RatingStore.Iso(e.StartedAt), e.StartedAt.UtcTicks, e.Quantity,
            (object?)e.CalledNumber ?? DBNull.Value, e.Country, cycle.ToString(), RatingStore.Iso(now));
        return await _usage.ExecuteNonQueryAsync(ct) == 1;
    }

    public async Task InsertRatedAsync(RatedEvent r, BillingCycle rated, BillingCycle bill, CancellationToken ct)
    {
        Bind(_rated, r.Source, r.EventId, r.Msisdn, rated.ToString(), bill.ToString(), RatingStore.Iso(r.StartedAt), r.StartedAt.UtcTicks,
            r.Type.ToString(), r.Category.ToString(), r.Quantity, r.FromAllowance, r.Chargeable, RatingStore.Dec(r.Charge),
            RatingStore.Dec(r.PassFee), r.Outcome.ToString(), (object?)r.Note ?? DBNull.Value);
        await _rated.ExecuteNonQueryAsync(ct);
    }

    public async ValueTask DisposeAsync()
    {
        await _usage.DisposeAsync();
        await _rated.DisposeAsync();
    }

    private static SqliteCommand Prepare(SqliteConnection connection, SqliteTransaction tx, string sql, params string[] names)
    {
        var cmd = connection.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        foreach (var name in names)
        {
            cmd.Parameters.Add(new SqliteParameter { ParameterName = name });
        }

        cmd.Prepare();
        return cmd;
    }

    private static void Bind(SqliteCommand cmd, params object[] values)
    {
        for (var i = 0; i < values.Length; i++)
        {
            cmd.Parameters[i].Value = values[i];
        }
    }
}
