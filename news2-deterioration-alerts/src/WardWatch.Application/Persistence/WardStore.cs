using System.Globalization;
using System.Text.Json;
using Microsoft.Data.Sqlite;
using WardWatch.Domain;

namespace WardWatch.Application.Persistence;

public sealed record ChartEntry(string MessageId, DateTimeOffset TakenAt, DateTimeOffset ReceivedAt, string Source, Vitals Vitals, int Score, ClinicalRisk Risk, bool Complete, bool WasCurrent);

public sealed record AlertHistoryEntry(long Seq, DateTimeOffset At, string Change, Responder Tier, AlertStatus Status, string Detail);

/// <summary>
/// SQLite persistence. Each engine operation's events are written in one transaction, so the database never holds
/// half an operation; the engine is rebuilt from these tables on start-up.
/// </summary>
public sealed class WardStore(Database database)
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    public async Task AdmitAsync(PatientState patient, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(patient);
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            INSERT INTO patients (id, ward, bed, initials, scale, admitted_at, next_due_at)
            VALUES ($id, $ward, $bed, $initials, $scale, $admitted, $due)
            """;
        cmd.Parameters.AddWithValue("$id", patient.Id);
        cmd.Parameters.AddWithValue("$ward", patient.Ward);
        cmd.Parameters.AddWithValue("$bed", patient.Bed);
        cmd.Parameters.AddWithValue("$initials", patient.Initials);
        cmd.Parameters.AddWithValue("$scale", (int)patient.Scale);
        cmd.Parameters.AddWithValue("$admitted", Time(patient.AdmittedAt));
        cmd.Parameters.AddWithValue("$due", Time(patient.NextDueAt));
        await cmd.ExecuteNonQueryAsync(ct);
    }

    /// <summary>Writes one operation's events and the touched patients' schedules atomically.</summary>
    public async Task SaveAsync(IReadOnlyList<WardEvent> events, IEnumerable<PatientState> touched, DateTimeOffset? dischargedAt = null, string? dischargedId = null, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(events);
        ArgumentNullException.ThrowIfNull(touched);
        await using var connection = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        foreach (var e in events)
        {
            switch (e)
            {
                case ObservationScored o:
                    await InsertObservationAsync(connection, tx, o, ct);
                    break;
                case AlertChanged a:
                    await UpsertAlertAsync(connection, tx, a, ct);
                    break;
                case ScaleChanged s:
                    await ExecAsync(connection, tx, "UPDATE patients SET scale = $scale WHERE id = $id", ct, ("$scale", (int)s.Scale), ("$id", s.PatientId));
                    await ExecAsync(connection, tx, "INSERT INTO scale_changes (patient_id, at, scale, changed_by) VALUES ($id, $at, $scale, $by)", ct, ("$id", s.PatientId), ("$at", Time(s.At)), ("$scale", (int)s.Scale), ("$by", s.ChangedBy));
                    break;
            }
        }

        foreach (var p in touched.DistinctBy(p => p.Id))
        {
            await ExecAsync(connection, tx, "UPDATE patients SET next_due_at = $due WHERE id = $id", ct, ("$due", Time(p.NextDueAt)), ("$id", p.Id));
        }

        if (dischargedId is not null && dischargedAt is { } at)
        {
            await ExecAsync(connection, tx, "UPDATE patients SET discharged_at = $at WHERE id = $id", ct, ("$at", Time(at)), ("$id", dischargedId));
        }

        await tx.CommitAsync(ct);
    }

    /// <summary>Rebuilds every current patient for the engine: schedule, latest set, trend history, alerts and recent message ids.</summary>
    public async Task LoadIntoAsync(WardEngine engine, DateTimeOffset now, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(engine);
        await using var connection = await database.OpenAsync(ct);
        var patients = new List<PatientState>();
        await using (var cmd = connection.CreateCommand())
        {
            cmd.CommandText = "SELECT id, ward, bed, initials, scale, admitted_at, next_due_at FROM patients WHERE discharged_at IS NULL ORDER BY id";
            await using var r = await cmd.ExecuteReaderAsync(ct);
            while (await r.ReadAsync(ct))
            {
                patients.Add(new PatientState(r.GetString(0), r.GetString(1), r.GetString(2), r.GetString(3), (Spo2Scale)r.GetInt32(4), Parse(r.GetString(5)))
                {
                    NextDueAt = Parse(r.GetString(6)),
                });
            }
        }

        var window = engine.Settings.Escalation.TrendWindow + TimeSpan.FromHours(1);
        foreach (var patient in patients)
        {
            var chart = await ChartAsync(patient.Id, null, connection, ct);
            if (chart.Count > 0)
            {
                var latest = chart.MaxBy(c => c.TakenAt)!;
                patient.Latest = new Observation(latest.MessageId, patient.Id, latest.TakenAt, latest.Vitals, latest.Source);
                patient.LatestScore = News2.Score(latest.Vitals, patient.Scale);
                foreach (var c in chart.Where(c => c.TakenAt >= latest.TakenAt - window).OrderBy(c => c.TakenAt))
                {
                    patient.History.Add((c.TakenAt, c.Score, c.Complete));
                }
            }

            foreach (var alert in await AlertsAsync(connection, patient.Id, activeOnly: true, ct))
            {
                if (alert.IsClinical)
                {
                    patient.Clinical = alert;
                }
                else
                {
                    patient.Overdue = alert;
                }
            }

            var seen = chart
                .Where(c => c.TakenAt >= now - engine.Settings.MaxBackdate - TimeSpan.FromHours(1))
                .Select(c => (c.MessageId, new Observation(c.MessageId, patient.Id, c.TakenAt, c.Vitals, c.Source).ContentHash(), c.TakenAt));
            engine.Restore(patient, seen);
        }

        await using var max = connection.CreateCommand();
        max.CommandText = "SELECT coalesce(max(id), 0) FROM alerts";
        engine.ReserveAlertIds(Convert.ToInt64(await max.ExecuteScalarAsync(ct), CultureInfo.InvariantCulture));
    }

    public async Task<bool> MessageExistsAsync(string messageId, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "SELECT 1 FROM observations WHERE message_id = $id";
        cmd.Parameters.AddWithValue("$id", messageId);
        return await cmd.ExecuteScalarAsync(ct) is not null;
    }

    public async Task<IReadOnlyList<ChartEntry>> ChartAsync(string patientId, DateTimeOffset? since, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct);
        return await ChartAsync(patientId, since, connection, ct);
    }

    public async Task<IReadOnlyList<AlertHistoryEntry>> AlertHistoryAsync(long alertId, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "SELECT seq, at, change, tier, status, detail FROM alert_history WHERE alert_id = $id ORDER BY seq";
        cmd.Parameters.AddWithValue("$id", alertId);
        await using var r = await cmd.ExecuteReaderAsync(ct);
        var list = new List<AlertHistoryEntry>();
        while (await r.ReadAsync(ct))
        {
            list.Add(new AlertHistoryEntry(r.GetInt64(0), Parse(r.GetString(1)), r.GetString(2), (Responder)r.GetInt32(3), Enum.Parse<AlertStatus>(r.GetString(4)), r.GetString(5)));
        }

        return list;
    }

    /// <summary>Response-time audit: per risk band, alerts raised and median/90th-percentile minutes to acknowledgement.</summary>
    public async Task<IReadOnlyList<ResponseAuditRow>> ResponseAuditAsync(string ward, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            WITH raised AS (
                SELECT a.id, a.reason, a.risk, min(h.at) AS raised_at
                FROM alerts a
                JOIN patients p ON p.id = a.patient_id
                JOIN alert_history h ON h.alert_id = a.id
                WHERE p.ward = $ward
                GROUP BY a.id
            ), acked AS (
                SELECT alert_id, min(at) AS acked_at FROM alert_history WHERE change = 'Acknowledged' GROUP BY alert_id
            ), escalated AS (
                SELECT alert_id, count(*) AS n FROM alert_history WHERE change IN ('Escalated', 'ReviewMissed') GROUP BY alert_id
            )
            SELECT r.reason, r.risk,
                   (julianday(k.acked_at) - julianday(r.raised_at)) * 1440.0 AS minutes,
                   coalesce(e.n, 0) AS escalations
            FROM raised r
            LEFT JOIN acked k ON k.alert_id = r.id
            LEFT JOIN escalated e ON e.alert_id = r.id
            """;
        cmd.Parameters.AddWithValue("$ward", ward);
        var rows = new List<(string Reason, int Risk, double? Minutes, int Escalations)>();
        await using (var r = await cmd.ExecuteReaderAsync(ct))
        {
            while (await r.ReadAsync(ct))
            {
                rows.Add((r.GetString(0), r.GetInt32(1), r.IsDBNull(2) ? null : r.GetDouble(2), r.GetInt32(3)));
            }
        }

        return rows
            .GroupBy(x => (x.Reason, x.Risk))
            .OrderByDescending(g => g.Key.Risk)
            .ThenBy(g => g.Key.Reason, StringComparer.Ordinal)
            .Select(g =>
            {
                var minutes = g.Where(x => x.Minutes is not null).Select(x => x.Minutes!.Value).Order().ToList();
                return new ResponseAuditRow(
                    Enum.Parse<AlertReason>(g.Key.Reason),
                    (ClinicalRisk)g.Key.Risk,
                    g.Count(),
                    minutes.Count,
                    Percentile(minutes, 0.5),
                    Percentile(minutes, 0.9),
                    g.Sum(x => x.Escalations));
            })
            .ToList();
    }

    private static double? Percentile(List<double> sorted, double p)
    {
        if (sorted.Count == 0)
        {
            return null;
        }

        var rank = p * (sorted.Count - 1);
        var lo = (int)Math.Floor(rank);
        var hi = (int)Math.Ceiling(rank);
        return Math.Round(sorted[lo] + ((sorted[hi] - sorted[lo]) * (rank - lo)), 1);
    }

    private static async Task<IReadOnlyList<ChartEntry>> ChartAsync(string patientId, DateTimeOffset? since, SqliteConnection connection, CancellationToken ct)
    {
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            SELECT message_id, taken_at, received_at, source, vitals_json, score, risk, complete, was_current
            FROM observations WHERE patient_id = $id AND taken_at >= $since ORDER BY taken_at, received_at
            """;
        cmd.Parameters.AddWithValue("$id", patientId);
        cmd.Parameters.AddWithValue("$since", since is { } s ? Time(s) : string.Empty);
        await using var r = await cmd.ExecuteReaderAsync(ct);
        var list = new List<ChartEntry>();
        while (await r.ReadAsync(ct))
        {
            list.Add(new ChartEntry(
                r.GetString(0),
                Parse(r.GetString(1)),
                Parse(r.GetString(2)),
                r.GetString(3),
                JsonSerializer.Deserialize<Vitals>(r.GetString(4), Json)!,
                r.GetInt32(5),
                (ClinicalRisk)r.GetInt32(6),
                r.GetInt32(7) == 1,
                r.GetInt32(8) == 1));
        }

        return list;
    }

    private static async Task<IReadOnlyList<Alert>> AlertsAsync(SqliteConnection connection, string patientId, bool activeOnly, CancellationToken ct)
    {
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            SELECT id, patient_id, reason, risk, score, tier, status, raised_at, due_at, escalations, acknowledged_by, resolved_by, note, closed_at
            FROM alerts WHERE patient_id = $id AND ($all = 1 OR status <> 'Resolved') ORDER BY id
            """;
        cmd.Parameters.AddWithValue("$id", patientId);
        cmd.Parameters.AddWithValue("$all", activeOnly ? 0 : 1);
        await using var r = await cmd.ExecuteReaderAsync(ct);
        var list = new List<Alert>();
        while (await r.ReadAsync(ct))
        {
            list.Add(new Alert(
                r.GetInt64(0),
                r.GetString(1),
                Enum.Parse<AlertReason>(r.GetString(2)),
                (ClinicalRisk)r.GetInt32(3),
                r.GetInt32(4),
                (Responder)r.GetInt32(5),
                Enum.Parse<AlertStatus>(r.GetString(6)),
                Parse(r.GetString(7)),
                Parse(r.GetString(8)),
                r.GetInt32(9),
                r.IsDBNull(10) ? null : r.GetString(10),
                r.IsDBNull(11) ? null : r.GetString(11),
                r.IsDBNull(12) ? null : r.GetString(12),
                r.IsDBNull(13) ? null : Parse(r.GetString(13))));
        }

        return list;
    }

    private static async Task InsertObservationAsync(SqliteConnection connection, SqliteTransaction tx, ObservationScored o, CancellationToken ct)
    {
        var obs = o.Observation;
        await ExecAsync(
            connection,
            tx,
            """
            INSERT INTO observations (message_id, patient_id, taken_at, received_at, source, content_hash, vitals_json, score, risk, complete, was_current)
            VALUES ($m, $p, $t, $r, $s, $h, $v, $score, $risk, $complete, $current)
            """,
            ct,
            ("$m", obs.MessageId),
            ("$p", obs.PatientId),
            ("$t", Time(obs.TakenAt)),
            ("$r", Time(o.At)),
            ("$s", obs.Source),
            ("$h", obs.ContentHash()),
            ("$v", JsonSerializer.Serialize(obs.Vitals, Json)),
            ("$score", o.Score.Total),
            ("$risk", (int)o.Score.Risk),
            ("$complete", o.Score.Complete ? 1 : 0),
            ("$current", o.Current ? 1 : 0));
    }

    private static async Task UpsertAlertAsync(SqliteConnection connection, SqliteTransaction tx, AlertChanged change, CancellationToken ct)
    {
        var a = change.Alert;
        await ExecAsync(
            connection,
            tx,
            """
            INSERT INTO alerts (id, patient_id, reason, risk, score, tier, status, raised_at, due_at, escalations, acknowledged_by, resolved_by, note, closed_at)
            VALUES ($id, $p, $reason, $risk, $score, $tier, $status, $raised, $due, $esc, $ack, $res, $note, $closed)
            ON CONFLICT (id) DO UPDATE SET reason = excluded.reason, risk = excluded.risk, score = excluded.score, tier = excluded.tier,
                status = excluded.status, due_at = excluded.due_at, escalations = excluded.escalations,
                acknowledged_by = excluded.acknowledged_by, resolved_by = excluded.resolved_by, note = excluded.note, closed_at = excluded.closed_at
            """,
            ct,
            ("$id", a.Id),
            ("$p", a.PatientId),
            ("$reason", a.Reason.ToString()),
            ("$risk", (int)a.Risk),
            ("$score", a.Score),
            ("$tier", (int)a.Tier),
            ("$status", a.Status.ToString()),
            ("$raised", Time(a.RaisedAt)),
            ("$due", Time(a.DueAt)),
            ("$esc", a.Escalations),
            ("$ack", a.AcknowledgedBy),
            ("$res", a.ResolvedBy),
            ("$note", a.Note),
            ("$closed", a.ClosedAt is { } c ? Time(c) : null));
        await ExecAsync(
            connection,
            tx,
            "INSERT INTO alert_history (alert_id, at, change, tier, status, detail) VALUES ($id, $at, $change, $tier, $status, $detail)",
            ct,
            ("$id", a.Id),
            ("$at", Time(change.At)),
            ("$change", change.Change.ToString()),
            ("$tier", (int)a.Tier),
            ("$status", a.Status.ToString()),
            ("$detail", change.Detail));
    }

    private static async Task ExecAsync(SqliteConnection connection, SqliteTransaction tx, string sql, CancellationToken ct, params (string Name, object? Value)[] parameters)
    {
        await using var cmd = connection.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        foreach (var (name, value) in parameters)
        {
            cmd.Parameters.AddWithValue(name, value ?? DBNull.Value);
        }

        await cmd.ExecuteNonQueryAsync(ct);
    }

    internal static string Time(DateTimeOffset t) => t.UtcDateTime.ToString("yyyy-MM-dd'T'HH:mm:ss.fffffff'Z'", CultureInfo.InvariantCulture);

    internal static DateTimeOffset Parse(string s) => DateTimeOffset.Parse(s, CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal | DateTimeStyles.AdjustToUniversal);
}

public sealed record ResponseAuditRow(AlertReason Reason, ClinicalRisk Risk, int Raised, int Acknowledged, double? MedianMinutesToAcknowledge, double? P90MinutesToAcknowledge, int Escalations);
