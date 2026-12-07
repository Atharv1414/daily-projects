using System.Globalization;
using System.Text.Json;
using Microsoft.Data.Sqlite;
using SmartCharging.Domain;

namespace SmartCharging.Application.Persistence;

public sealed record SessionRecord(
    string Id,
    string ChargerId,
    string SiteId,
    string FeederId,
    string VehicleRef,
    Priority Priority,
    DateTimeOffset PluggedInAt,
    DateTimeOffset DepartsAt,
    long RequestedWh,
    long FloorWh,
    double MaxKw,
    long DeliveredWh,
    string Status,
    DateTimeOffset? StoppedAt)
{
    public PlugIn ToPlugIn() =>
        new(Id, ChargerId, FeederId, VehicleRef, PluggedInAt, DepartsAt, RequestedWh / 1000.0, FloorWh / 1000.0, MaxKw, Priority);
}

public sealed record PlanRecord(
    long Id,
    string SiteId,
    int Version,
    string Strategy,
    DateTimeOffset CreatedAt,
    DateTimeOffset HorizonStart,
    int Slots,
    double ElapsedMs,
    ScheduleReport Report);

public sealed record SetpointRecord(string SessionId, int Slot, double Kw);

public sealed record MeterOutcome(bool Duplicate, long DeliveredWh);

/// <summary>All SQL lives here. Each public method is one transaction.</summary>
public sealed class ChargingStore(Database database)
{
    private const int SqliteConstraint = 19;
    private static readonly TimeSpan ClockSkew = TimeSpan.FromMinutes(2);

    public static string Iso(DateTimeOffset at) => at.UtcDateTime.ToString("yyyy-MM-dd'T'HH:mm:ss.fffffff'Z'", CultureInfo.InvariantCulture);

    private static DateTimeOffset ParseIso(string text) =>
        DateTimeOffset.Parse(text, CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal);

    public async Task SeedSiteAsync(SiteTopology site, IEnumerable<Charger> chargers, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await c.BeginTransactionAsync(ct);
        await ExecAsync(c, tx, "INSERT OR IGNORE INTO sites (id, name, import_capacity_kw) VALUES ($id, $n, $k)", ct, ("$id", site.Id), ("$n", site.Name), ("$k", site.ImportCapacityKw));
        foreach (var f in site.Feeders)
        {
            await ExecAsync(c, tx, "INSERT OR IGNORE INTO feeders (id, site_id, capacity_kw) VALUES ($id, $s, $k)", ct, ("$id", f.Id), ("$s", site.Id), ("$k", f.CapacityKw));
        }

        foreach (var ch in chargers)
        {
            await ExecAsync(c, tx, "INSERT OR IGNORE INTO chargers (id, site_id, feeder_id, rated_kw, direct_current) VALUES ($id, $s, $f, $k, $dc)", ct,
                ("$id", ch.Id), ("$s", site.Id), ("$f", ch.FeederId), ("$k", ch.RatedKw), ("$dc", ch.DirectCurrent ? 1 : 0));
        }

        await tx.CommitAsync(ct);
    }

    public async Task<SiteTopology> GetSiteAsync(string siteId, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var cmd = Command(c, null, "SELECT name, import_capacity_kw FROM sites WHERE id = $id", ("$id", siteId));
        await using var r = await cmd.ExecuteReaderAsync(ct);
        if (!await r.ReadAsync(ct))
        {
            throw new NotFoundException($"Site '{siteId}' does not exist.");
        }

        var name = r.GetString(0);
        var capacity = r.GetDouble(1);
        await r.CloseAsync();
        var feeders = new List<Feeder>();
        await using var fc = Command(c, null, "SELECT id, capacity_kw FROM feeders WHERE site_id = $id ORDER BY id", ("$id", siteId));
        await using var fr = await fc.ExecuteReaderAsync(ct);
        while (await fr.ReadAsync(ct))
        {
            feeders.Add(new Feeder(fr.GetString(0), fr.GetDouble(1)));
        }

        return new SiteTopology(siteId, name, capacity, feeders);
    }

    public async Task<List<Charger>> GetChargersAsync(string siteId, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var cmd = Command(c, null, "SELECT id, feeder_id, rated_kw, direct_current FROM chargers WHERE site_id = $s ORDER BY id", ("$s", siteId));
        await using var r = await cmd.ExecuteReaderAsync(ct);
        var list = new List<Charger>();
        while (await r.ReadAsync(ct))
        {
            list.Add(new Charger(r.GetString(0), r.GetString(1), r.GetDouble(2), r.GetInt32(3) == 1));
        }

        return list;
    }

    public async Task<(Charger Charger, string SiteId)> GetChargerAsync(string chargerId, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var cmd = Command(c, null, "SELECT id, feeder_id, rated_kw, direct_current, site_id FROM chargers WHERE id = $id", ("$id", chargerId));
        await using var r = await cmd.ExecuteReaderAsync(ct);
        if (!await r.ReadAsync(ct))
        {
            throw new NotFoundException($"Charger '{chargerId}' does not exist.");
        }

        return (new Charger(r.GetString(0), r.GetString(1), r.GetDouble(2), r.GetInt32(3) == 1), r.GetString(4));
    }

    public async Task InsertSessionAsync(SessionRecord s, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        try
        {
            await ExecAsync(c, null,
                """
                INSERT INTO sessions (id, charger_id, vehicle_ref, priority, plugged_in_at, departs_at, requested_wh, floor_wh, max_kw)
                VALUES ($id, $ch, $v, $p, $in, $out, $req, $floor, $max)
                """,
                ct,
                ("$id", s.Id), ("$ch", s.ChargerId), ("$v", s.VehicleRef), ("$p", s.Priority.ToString()),
                ("$in", Iso(s.PluggedInAt)), ("$out", Iso(s.DepartsAt)), ("$req", s.RequestedWh), ("$floor", s.FloorWh), ("$max", s.MaxKw));
        }
        catch (SqliteException e) when (e.SqliteErrorCode == SqliteConstraint)
        {
            throw new ConflictException($"Charger '{s.ChargerId}' already has an active session, or session '{s.Id}' exists.");
        }
    }

    private const string SessionColumns =
        """
        s.id, s.charger_id, c.site_id, c.feeder_id, s.vehicle_ref, s.priority, s.plugged_in_at, s.departs_at,
        s.requested_wh, s.floor_wh, s.max_kw, s.delivered_wh, s.status, s.stopped_at
        FROM sessions s JOIN chargers c ON c.id = s.charger_id
        """;

    public async Task<SessionRecord> GetSessionAsync(string id, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return await ReadSessionAsync(c, null, id, ct) ?? throw new NotFoundException($"Session '{id}' does not exist.");
    }

    public async Task<List<SessionRecord>> ActiveSessionsAsync(string siteId, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var cmd = Command(c, null, $"SELECT {SessionColumns} WHERE c.site_id = $s AND s.status = 'active' ORDER BY s.id", ("$s", siteId));
        await using var r = await cmd.ExecuteReaderAsync(ct);
        var list = new List<SessionRecord>();
        while (await r.ReadAsync(ct))
        {
            list.Add(ReadSession(r));
        }

        return list;
    }

    /// <summary>
    /// Stores a cumulative meter value. Replays of the same message are no-ops; a reused id with different content,
    /// or a value that would make the meter run backwards in time order, is refused.
    /// </summary>
    public async Task<MeterOutcome> RecordMeterAsync(string messageId, string sessionId, DateTimeOffset readAt, long energyWh, DateTimeOffset receivedAt, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await c.BeginTransactionAsync(System.Data.IsolationLevel.Serializable, ct);
        var session = await ReadSessionAsync(c, tx, sessionId, ct) ?? throw new NotFoundException($"Session '{sessionId}' does not exist.");

        await using (var existing = Command(c, tx, "SELECT session_id, read_at, energy_wh FROM meter_readings WHERE message_id = $m", ("$m", messageId)))
        await using (var r = await existing.ExecuteReaderAsync(ct))
        {
            if (await r.ReadAsync(ct))
            {
                var same = r.GetString(0) == sessionId && ParseIso(r.GetString(1)) == readAt && r.GetInt64(2) == energyWh;
                if (!same)
                {
                    throw new ConflictException($"Message '{messageId}' was already used for a different reading.");
                }

                return new MeterOutcome(true, session.DeliveredWh);
            }
        }

        if (session.Status != "active")
        {
            throw new ConflictException($"Session '{sessionId}' has already stopped.");
        }

        // Charger clocks drift and report whole seconds, so allow a little skew before the plug-in time.
        if (readAt < session.PluggedInAt - ClockSkew)
        {
            throw new ValidationException("Reading is before the plug-in time.", ["readAt"]);
        }

        var at = Iso(readAt);
        var earlierHigher = await ScalarAsync(c, tx, "SELECT COUNT(*) FROM meter_readings WHERE session_id = $s AND read_at <= $t AND energy_wh > $e", ct, ("$s", sessionId), ("$t", at), ("$e", energyWh));
        var laterLower = await ScalarAsync(c, tx, "SELECT COUNT(*) FROM meter_readings WHERE session_id = $s AND read_at >= $t AND energy_wh < $e", ct, ("$s", sessionId), ("$t", at), ("$e", energyWh));
        if (earlierHigher > 0 || laterLower > 0)
        {
            throw new ValidationException("The meter would run backwards: readings must not decrease over time.", ["energyWh"]);
        }

        await ExecAsync(c, tx, "INSERT INTO meter_readings (message_id, session_id, read_at, energy_wh, received_at) VALUES ($m, $s, $t, $e, $r)", ct,
            ("$m", messageId), ("$s", sessionId), ("$t", at), ("$e", energyWh), ("$r", Iso(receivedAt)));
        var delivered = Math.Max(session.DeliveredWh, energyWh);
        await ExecAsync(c, tx, "UPDATE sessions SET delivered_wh = $d WHERE id = $s", ct, ("$d", delivered), ("$s", sessionId));
        await tx.CommitAsync(ct);
        return new MeterOutcome(false, delivered);
    }

    public async Task<SessionRecord> StopSessionAsync(string sessionId, DateTimeOffset at, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await c.BeginTransactionAsync(ct);
        var session = await ReadSessionAsync(c, tx, sessionId, ct) ?? throw new NotFoundException($"Session '{sessionId}' does not exist.");
        if (session.Status == "completed")
        {
            return session;
        }

        await ExecAsync(c, tx, "UPDATE sessions SET status = 'completed', stopped_at = $t WHERE id = $s", ct, ("$t", Iso(at)), ("$s", sessionId));
        var stopped = (await ReadSessionAsync(c, tx, sessionId, ct))!;
        await tx.CommitAsync(ct);
        return stopped;
    }

    public async Task InsertFlexEventAsync(string siteId, FlexEvent e, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        try
        {
            await ExecAsync(c, null, "INSERT INTO flex_events (id, site_id, starts_at, ends_at, import_cap_kw, pounds_per_mwh) VALUES ($id, $s, $f, $t, $k, $p)", ct,
                ("$id", e.Id), ("$s", siteId), ("$f", Iso(e.From)), ("$t", Iso(e.To)), ("$k", e.ImportCapKw), ("$p", e.PoundsPerMwh.ToString(CultureInfo.InvariantCulture)));
        }
        catch (SqliteException ex) when (ex.SqliteErrorCode == SqliteConstraint)
        {
            throw new ConflictException($"Flex event '{e.Id}' already exists.");
        }
    }

    public async Task<List<FlexEvent>> FlexEventsAsync(string siteId, DateTimeOffset from, DateTimeOffset to, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var cmd = Command(c, null, "SELECT id, starts_at, ends_at, import_cap_kw, pounds_per_mwh FROM flex_events WHERE site_id = $s AND starts_at < $to AND ends_at > $from ORDER BY starts_at",
            ("$s", siteId), ("$from", Iso(from)), ("$to", Iso(to)));
        await using var r = await cmd.ExecuteReaderAsync(ct);
        var list = new List<FlexEvent>();
        while (await r.ReadAsync(ct))
        {
            list.Add(new FlexEvent(r.GetString(0), ParseIso(r.GetString(1)), ParseIso(r.GetString(2)), r.GetDouble(3), decimal.Parse(r.GetString(4), CultureInfo.InvariantCulture)));
        }

        return list;
    }

    /// <summary>Writes a new plan version and its non-zero setpoints in one transaction.</summary>
    public async Task<PlanRecord> SavePlanAsync(Schedule schedule, ScheduleReport report, DateTimeOffset createdAt, double elapsedMs, CancellationToken ct = default)
    {
        var p = schedule.Problem;
        await using var c = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await c.BeginTransactionAsync(System.Data.IsolationLevel.Serializable, ct);
        var version = (int)await ScalarAsync(c, tx, "SELECT COALESCE(MAX(version), 0) + 1 FROM plans WHERE site_id = $s", ct, ("$s", p.Site.Id));
        var json = JsonSerializer.Serialize(report);
        var id = await ScalarAsync(c, tx,
            """
            INSERT INTO plans (site_id, version, strategy, created_at, horizon_start, slots, elapsed_ms, report_json)
            VALUES ($s, $v, $st, $c, $h, $n, $e, $j) RETURNING id
            """,
            ct,
            ("$s", p.Site.Id), ("$v", version), ("$st", schedule.Strategy), ("$c", Iso(createdAt)), ("$h", Iso(p.HorizonStart)), ("$n", p.SlotCount), ("$e", elapsedMs), ("$j", json));

        await using var insert = Command(c, tx, "INSERT INTO plan_setpoints (plan_id, session_id, slot, kw) VALUES ($p, $s, $t, $k)");
        var pp = insert.Parameters.Add("$p", SqliteType.Integer);
        var ps = insert.Parameters.Add("$s", SqliteType.Text);
        var pt = insert.Parameters.Add("$t", SqliteType.Integer);
        var pk = insert.Parameters.Add("$k", SqliteType.Real);
        pp.Value = id;
        for (var i = 0; i < p.Sessions.Count; i++)
        {
            for (var t = 0; t < p.SlotCount; t++)
            {
                if (schedule[i, t] > 0)
                {
                    ps.Value = p.Sessions[i].Id;
                    pt.Value = t;
                    pk.Value = schedule.SetpointKw(i, t);
                    await insert.ExecuteNonQueryAsync(ct);
                }
            }
        }

        await tx.CommitAsync(ct);
        return new PlanRecord(id, p.Site.Id, version, schedule.Strategy, createdAt, p.HorizonStart, p.SlotCount, elapsedMs, report);
    }

    public async Task<PlanRecord?> LatestPlanAsync(string siteId, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var cmd = Command(c, null, "SELECT id, version, strategy, created_at, horizon_start, slots, elapsed_ms, report_json FROM plans WHERE site_id = $s ORDER BY version DESC LIMIT 1", ("$s", siteId));
        await using var r = await cmd.ExecuteReaderAsync(ct);
        if (!await r.ReadAsync(ct))
        {
            return null;
        }

        return new PlanRecord(r.GetInt64(0), siteId, r.GetInt32(1), r.GetString(2), ParseIso(r.GetString(3)), ParseIso(r.GetString(4)), r.GetInt32(5), r.GetDouble(6),
            JsonSerializer.Deserialize<ScheduleReport>(r.GetString(7))!);
    }

    public async Task<List<SetpointRecord>> SetpointsAsync(long planId, string? sessionId = null, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var cmd = Command(c, null, "SELECT session_id, slot, kw FROM plan_setpoints WHERE plan_id = $p AND ($s IS NULL OR session_id = $s) ORDER BY session_id, slot",
            ("$p", planId), ("$s", (object?)sessionId ?? DBNull.Value));
        await using var r = await cmd.ExecuteReaderAsync(ct);
        var list = new List<SetpointRecord>();
        while (await r.ReadAsync(ct))
        {
            list.Add(new SetpointRecord(r.GetString(0), r.GetInt32(1), r.GetDouble(2)));
        }

        return list;
    }

    private static async Task<SessionRecord?> ReadSessionAsync(SqliteConnection c, SqliteTransaction? tx, string id, CancellationToken ct)
    {
        await using var cmd = Command(c, tx, $"SELECT {SessionColumns} WHERE s.id = $id", ("$id", id));
        await using var r = await cmd.ExecuteReaderAsync(ct);
        return await r.ReadAsync(ct) ? ReadSession(r) : null;
    }

    private static SessionRecord ReadSession(SqliteDataReader r) => new(
        r.GetString(0),
        r.GetString(1),
        r.GetString(2),
        r.GetString(3),
        r.GetString(4),
        Enum.Parse<Priority>(r.GetString(5)),
        ParseIso(r.GetString(6)),
        ParseIso(r.GetString(7)),
        r.GetInt64(8),
        r.GetInt64(9),
        r.GetDouble(10),
        r.GetInt64(11),
        r.GetString(12),
        r.IsDBNull(13) ? null : ParseIso(r.GetString(13)));

    private static SqliteCommand Command(SqliteConnection c, SqliteTransaction? tx, string sql, params (string Name, object? Value)[] args)
    {
        var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        foreach (var (name, value) in args)
        {
            cmd.Parameters.AddWithValue(name, value ?? DBNull.Value);
        }

        return cmd;
    }

    private static async Task ExecAsync(SqliteConnection c, SqliteTransaction? tx, string sql, CancellationToken ct, params (string Name, object? Value)[] args)
    {
        await using var cmd = Command(c, tx, sql, args);
        await cmd.ExecuteNonQueryAsync(ct);
    }

    private static async Task<long> ScalarAsync(SqliteConnection c, SqliteTransaction? tx, string sql, CancellationToken ct, params (string Name, object? Value)[] args)
    {
        await using var cmd = Command(c, tx, sql, args);
        return Convert.ToInt64(await cmd.ExecuteScalarAsync(ct), CultureInfo.InvariantCulture);
    }
}
