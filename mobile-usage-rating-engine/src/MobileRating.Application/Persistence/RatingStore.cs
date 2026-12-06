using System.Globalization;
using System.Text.Json;
using Microsoft.Data.Sqlite;
using MobileRating.Domain;

namespace MobileRating.Application.Persistence;

/// <summary>SQL for the rating tables. Every method works inside a caller-owned connection and transaction.</summary>
internal static class RatingStore
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    public static string Iso(DateTimeOffset t) => t.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture);

    public static string Dec(decimal d) => d.ToString(CultureInfo.InvariantCulture);

    public static decimal ParseDec(string s) => decimal.Parse(s, NumberStyles.Number, CultureInfo.InvariantCulture);

    public static async Task UpsertSubscriberAsync(SqliteConnection c, SqliteTransaction? tx, Subscriber s, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, """
            INSERT INTO subscribers (msisdn, plan_code, joined_on, spend_cap, premium_opt_in, created_at)
            VALUES ($m, $p, $j, $cap, $prem, $now)
            ON CONFLICT (msisdn) DO UPDATE SET plan_code = excluded.plan_code, spend_cap = excluded.spend_cap,
                premium_opt_in = excluded.premium_opt_in
            """);
        cmd.Parameters.AddWithValue("$m", s.Msisdn);
        cmd.Parameters.AddWithValue("$p", s.PlanCode);
        cmd.Parameters.AddWithValue("$j", s.JoinedOn.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture));
        cmd.Parameters.AddWithValue("$cap", s.SpendCap is { } cap ? Dec(cap) : DBNull.Value);
        cmd.Parameters.AddWithValue("$prem", s.PremiumOptIn ? 1 : 0);
        cmd.Parameters.AddWithValue("$now", Iso(DateTimeOffset.UtcNow));
        await cmd.ExecuteNonQueryAsync(ct);
    }

    public static async Task<Subscriber?> GetSubscriberAsync(SqliteConnection c, SqliteTransaction? tx, string msisdn, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, "SELECT msisdn, plan_code, joined_on, spend_cap, premium_opt_in FROM subscribers WHERE msisdn = $m");
        cmd.Parameters.AddWithValue("$m", msisdn);
        await using var r = await cmd.ExecuteReaderAsync(ct);
        return await r.ReadAsync(ct) ? ReadSubscriber(r) : null;
    }

    public static async Task<List<Subscriber>> SubscribersJoinedByAsync(SqliteConnection c, SqliteTransaction tx, DateOnly lastDay, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, "SELECT msisdn, plan_code, joined_on, spend_cap, premium_opt_in FROM subscribers WHERE joined_on <= $d ORDER BY msisdn");
        cmd.Parameters.AddWithValue("$d", lastDay.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture));
        var list = new List<Subscriber>();
        await using var r = await cmd.ExecuteReaderAsync(ct);
        while (await r.ReadAsync(ct))
        {
            list.Add(ReadSubscriber(r));
        }

        return list;
    }

    /// <summary>Inserts a raw record; returns false when (source, event_id) already exists (a duplicate delivery).</summary>
    public static async Task<bool> TryInsertUsageAsync(SqliteConnection c, SqliteTransaction tx, UsageEvent e, BillingCycle cycle, DateTimeOffset now, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, """
            INSERT INTO usage_events (source, event_id, msisdn, usage_type, started_at, started_ticks, quantity, called_number, country, cycle, received_at)
            VALUES ($s, $e, $m, $t, $at, $ticks, $q, $called, $country, $cycle, $now)
            ON CONFLICT (source, event_id) DO NOTHING
            """);
        cmd.Parameters.AddWithValue("$s", e.Source);
        cmd.Parameters.AddWithValue("$e", e.EventId);
        cmd.Parameters.AddWithValue("$m", e.Msisdn);
        cmd.Parameters.AddWithValue("$t", e.Type.ToString());
        cmd.Parameters.AddWithValue("$at", Iso(e.StartedAt));
        cmd.Parameters.AddWithValue("$ticks", e.StartedAt.UtcTicks);
        cmd.Parameters.AddWithValue("$q", e.Quantity);
        cmd.Parameters.AddWithValue("$called", (object?)e.CalledNumber ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$country", e.Country);
        cmd.Parameters.AddWithValue("$cycle", cycle.ToString());
        cmd.Parameters.AddWithValue("$now", Iso(now));
        return await cmd.ExecuteNonQueryAsync(ct) == 1;
    }

    public static async Task<List<UsageEvent>> UsageForCycleAsync(SqliteConnection c, SqliteTransaction tx, string msisdn, BillingCycle cycle, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, """
            SELECT source, event_id, msisdn, usage_type, started_at, quantity, called_number, country
            FROM usage_events WHERE msisdn = $m AND cycle = $c ORDER BY started_ticks, event_id
            """);
        cmd.Parameters.AddWithValue("$m", msisdn);
        cmd.Parameters.AddWithValue("$c", cycle.ToString());
        var list = new List<UsageEvent>();
        await using var r = await cmd.ExecuteReaderAsync(ct);
        while (await r.ReadAsync(ct))
        {
            list.Add(new UsageEvent(r.GetString(0), r.GetString(1), r.GetString(2), Enum.Parse<UsageType>(r.GetString(3)),
                DateTimeOffset.Parse(r.GetString(4), CultureInfo.InvariantCulture), r.GetInt64(5), r.IsDBNull(6) ? null : r.GetString(6), r.GetString(7)));
        }

        return list;
    }

    public static async Task<CycleState?> GetStateAsync(SqliteConnection c, SqliteTransaction? tx, string msisdn, BillingCycle cycle, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, "SELECT state_json FROM cycle_state WHERE msisdn = $m AND cycle = $c");
        cmd.Parameters.AddWithValue("$m", msisdn);
        cmd.Parameters.AddWithValue("$c", cycle.ToString());
        return await cmd.ExecuteScalarAsync(ct) is string json ? JsonSerializer.Deserialize<CycleState>(json, Json) : null;
    }

    public static async Task SaveStateAsync(SqliteConnection c, SqliteTransaction tx, string msisdn, BillingCycle cycle, CycleState state, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, """
            INSERT INTO cycle_state (msisdn, cycle, state_json, updated_at) VALUES ($m, $c, $j, $now)
            ON CONFLICT (msisdn, cycle) DO UPDATE SET state_json = excluded.state_json, updated_at = excluded.updated_at
            """);
        cmd.Parameters.AddWithValue("$m", msisdn);
        cmd.Parameters.AddWithValue("$c", cycle.ToString());
        cmd.Parameters.AddWithValue("$j", JsonSerializer.Serialize(state, Json));
        cmd.Parameters.AddWithValue("$now", Iso(DateTimeOffset.UtcNow));
        await cmd.ExecuteNonQueryAsync(ct);
    }

    public static async Task DeleteRatedAsync(SqliteConnection c, SqliteTransaction tx, string msisdn, BillingCycle cycle, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, "DELETE FROM rated_events WHERE msisdn = $m AND rated_cycle = $c");
        cmd.Parameters.AddWithValue("$m", msisdn);
        cmd.Parameters.AddWithValue("$c", cycle.ToString());
        await cmd.ExecuteNonQueryAsync(ct);
    }

    public static async Task InsertRatedAsync(SqliteConnection c, SqliteTransaction tx, RatedEvent r, BillingCycle rated, BillingCycle bill, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, """
            INSERT INTO rated_events (source, event_id, msisdn, rated_cycle, bill_cycle, started_at, started_ticks, usage_type, category,
                quantity, from_allowance, chargeable, charge, pass_fee, outcome, note)
            VALUES ($s, $e, $m, $rc, $bc, $at, $ticks, $t, $cat, $q, $fa, $ch, $charge, $pass, $o, $note)
            """);
        cmd.Parameters.AddWithValue("$s", r.Source);
        cmd.Parameters.AddWithValue("$e", r.EventId);
        cmd.Parameters.AddWithValue("$m", r.Msisdn);
        cmd.Parameters.AddWithValue("$rc", rated.ToString());
        cmd.Parameters.AddWithValue("$bc", bill.ToString());
        cmd.Parameters.AddWithValue("$at", Iso(r.StartedAt));
        cmd.Parameters.AddWithValue("$ticks", r.StartedAt.UtcTicks);
        cmd.Parameters.AddWithValue("$t", r.Type.ToString());
        cmd.Parameters.AddWithValue("$cat", r.Category.ToString());
        cmd.Parameters.AddWithValue("$q", r.Quantity);
        cmd.Parameters.AddWithValue("$fa", r.FromAllowance);
        cmd.Parameters.AddWithValue("$ch", r.Chargeable);
        cmd.Parameters.AddWithValue("$charge", Dec(r.Charge));
        cmd.Parameters.AddWithValue("$pass", Dec(r.PassFee));
        cmd.Parameters.AddWithValue("$o", r.Outcome.ToString());
        cmd.Parameters.AddWithValue("$note", (object?)r.Note ?? DBNull.Value);
        await cmd.ExecuteNonQueryAsync(ct);
    }

    private const string RatedColumns = """
        source, event_id, msisdn, started_at, usage_type, category, quantity, from_allowance, chargeable, charge, pass_fee, outcome, note, rated_cycle
        """;

    public static async Task<List<BillableEvent>> RatedForBillAsync(SqliteConnection c, SqliteTransaction? tx, string msisdn, BillingCycle bill, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, $"SELECT {RatedColumns} FROM rated_events WHERE msisdn = $m AND bill_cycle = $b ORDER BY started_ticks, event_id");
        cmd.Parameters.AddWithValue("$m", msisdn);
        cmd.Parameters.AddWithValue("$b", bill.ToString());
        var list = new List<BillableEvent>();
        await using var r = await cmd.ExecuteReaderAsync(ct);
        while (await r.ReadAsync(ct))
        {
            list.Add(new BillableEvent(ReadRated(r), BillingCycle.Parse(r.GetString(13))));
        }

        return list;
    }

    public static async Task<(List<RatedEvent> Items, int Total)> RatedPageAsync(
        SqliteConnection c, string msisdn, BillingCycle cycle, int page, int pageSize, CancellationToken ct)
    {
        await using var count = Command(c, null, "SELECT COUNT(*) FROM rated_events WHERE msisdn = $m AND rated_cycle = $c");
        count.Parameters.AddWithValue("$m", msisdn);
        count.Parameters.AddWithValue("$c", cycle.ToString());
        var total = Convert.ToInt32(await count.ExecuteScalarAsync(ct), CultureInfo.InvariantCulture);

        await using var cmd = Command(c, null, $"""
            SELECT {RatedColumns} FROM rated_events WHERE msisdn = $m AND rated_cycle = $c
            ORDER BY started_ticks, event_id LIMIT $take OFFSET $skip
            """);
        cmd.Parameters.AddWithValue("$m", msisdn);
        cmd.Parameters.AddWithValue("$c", cycle.ToString());
        cmd.Parameters.AddWithValue("$take", pageSize);
        cmd.Parameters.AddWithValue("$skip", (page - 1) * pageSize);
        var items = new List<RatedEvent>();
        await using var r = await cmd.ExecuteReaderAsync(ct);
        while (await r.ReadAsync(ct))
        {
            items.Add(ReadRated(r));
        }

        return (items, total);
    }

    public static async Task<HashSet<BillingCycle>> ClosedCyclesAsync(SqliteConnection c, SqliteTransaction? tx, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, "SELECT cycle FROM cycle_closures");
        var set = new HashSet<BillingCycle>();
        await using var r = await cmd.ExecuteReaderAsync(ct);
        while (await r.ReadAsync(ct))
        {
            set.Add(BillingCycle.Parse(r.GetString(0)));
        }

        return set;
    }

    public static async Task InsertBillAsync(SqliteConnection c, SqliteTransaction tx, Bill bill, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, "INSERT INTO bills (msisdn, cycle, total, bill_json, created_at) VALUES ($m, $c, $t, $j, $now)");
        cmd.Parameters.AddWithValue("$m", bill.Msisdn);
        cmd.Parameters.AddWithValue("$c", bill.Cycle);
        cmd.Parameters.AddWithValue("$t", Dec(bill.Total));
        cmd.Parameters.AddWithValue("$j", JsonSerializer.Serialize(bill, Json));
        cmd.Parameters.AddWithValue("$now", Iso(DateTimeOffset.UtcNow));
        await cmd.ExecuteNonQueryAsync(ct);
    }

    public static async Task<Bill?> GetBillAsync(SqliteConnection c, string msisdn, BillingCycle cycle, CancellationToken ct)
    {
        await using var cmd = Command(c, null, "SELECT bill_json FROM bills WHERE msisdn = $m AND cycle = $c");
        cmd.Parameters.AddWithValue("$m", msisdn);
        cmd.Parameters.AddWithValue("$c", cycle.ToString());
        return await cmd.ExecuteScalarAsync(ct) is string json ? JsonSerializer.Deserialize<Bill>(json, Json) : null;
    }

    public static async Task<(int Bills, decimal Total)?> GetClosureAsync(SqliteConnection c, SqliteTransaction? tx, BillingCycle cycle, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, "SELECT bills, total FROM cycle_closures WHERE cycle = $c");
        cmd.Parameters.AddWithValue("$c", cycle.ToString());
        await using var r = await cmd.ExecuteReaderAsync(ct);
        return await r.ReadAsync(ct) ? (r.GetInt32(0), ParseDec(r.GetString(1))) : null;
    }

    public static async Task InsertClosureAsync(SqliteConnection c, SqliteTransaction tx, BillingCycle cycle, int bills, decimal total, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, "INSERT INTO cycle_closures (cycle, closed_at, bills, total) VALUES ($c, $now, $b, $t)");
        cmd.Parameters.AddWithValue("$c", cycle.ToString());
        cmd.Parameters.AddWithValue("$now", Iso(DateTimeOffset.UtcNow));
        cmd.Parameters.AddWithValue("$b", bills);
        cmd.Parameters.AddWithValue("$t", Dec(total));
        await cmd.ExecuteNonQueryAsync(ct);
    }

    public static async Task LogRerateAsync(SqliteConnection c, SqliteTransaction tx, string msisdn, BillingCycle cycle, string reason, int records, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, "INSERT INTO rerate_log (msisdn, cycle, reason, records, at) VALUES ($m, $c, $r, $n, $now)");
        cmd.Parameters.AddWithValue("$m", msisdn);
        cmd.Parameters.AddWithValue("$c", cycle.ToString());
        cmd.Parameters.AddWithValue("$r", reason);
        cmd.Parameters.AddWithValue("$n", records);
        cmd.Parameters.AddWithValue("$now", Iso(DateTimeOffset.UtcNow));
        await cmd.ExecuteNonQueryAsync(ct);
    }

    public static async Task<long> ScalarAsync(SqliteConnection c, string sql, CancellationToken ct)
    {
        await using var cmd = Command(c, null, sql);
        return Convert.ToInt64(await cmd.ExecuteScalarAsync(ct), CultureInfo.InvariantCulture);
    }

    private static SqliteCommand Command(SqliteConnection c, SqliteTransaction? tx, string sql)
    {
        var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        return cmd;
    }

    private static Subscriber ReadSubscriber(SqliteDataReader r) => new(
        r.GetString(0),
        r.GetString(1),
        DateOnly.ParseExact(r.GetString(2), "yyyy-MM-dd", CultureInfo.InvariantCulture),
        r.IsDBNull(3) ? null : ParseDec(r.GetString(3)),
        r.GetInt32(4) == 1);

    private static RatedEvent ReadRated(SqliteDataReader r) => new(
        r.GetString(0),
        r.GetString(1),
        r.GetString(2),
        DateTimeOffset.Parse(r.GetString(3), CultureInfo.InvariantCulture),
        Enum.Parse<UsageType>(r.GetString(4)),
        Enum.Parse<ChargeCategory>(r.GetString(5)),
        r.GetInt64(6),
        r.GetInt64(7),
        r.GetInt64(8),
        ParseDec(r.GetString(9)),
        ParseDec(r.GetString(10)),
        Enum.Parse<RatingOutcome>(r.GetString(11)),
        r.IsDBNull(12) ? null : r.GetString(12));
}
