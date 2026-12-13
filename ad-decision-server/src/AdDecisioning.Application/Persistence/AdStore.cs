using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;
using AdDecisioning.Domain;
using Microsoft.Data.Sqlite;

namespace AdDecisioning.Application.Persistence;

public sealed record DeliveryRow(string LineItemId, long Impressions, long RevenueMillipence, long LateBeacons);

public sealed record StoredSlot(int Slot, string LineItemId, string CreativeId, int DurationSeconds, long PriceMillipence, bool Played);

public sealed record StoredDecision(string DecisionId, string RequestId, string HouseholdId, DateTimeOffset DecidedAt, int PodOffered, int PodFilled, IReadOnlyList<StoredSlot> Slots);

/// <summary>Beacon outcome per (decision, slot) after a batch write.</summary>
public enum BeaconWrite
{
    Inserted,
    Duplicate,
    UnknownSlot,
}

/// <summary>All SQL lives here. Times are stored as ISO-8601 UTC text so they sort correctly.</summary>
public sealed class AdStore(Database db)
{
    internal static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Converters = { new JsonStringEnumConverter() } };

    public async Task<IReadOnlyList<(LineItem Line, int Version)>> LineItemsAsync(CancellationToken ct = default)
    {
        await using var connection = await db.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            SELECT id, advertiser, tier, category, cpm_pence, impression_goal, flight_start, flight_end,
                   creatives_json, targeting_json, cap_max, cap_window_min, first_in_break, active, version
            FROM line_items ORDER BY id
            """;
        var rows = new List<(LineItem, int)>();
        await using var r = await cmd.ExecuteReaderAsync(ct);
        while (await r.ReadAsync(ct))
        {
            var cap = r.IsDBNull(10) ? null : new FrequencyCap(r.GetInt32(10), r.GetInt32(11));
            var line = new LineItem(
                r.GetString(0),
                r.GetString(1),
                Enum.Parse<Tier>(r.GetString(2)),
                Enum.Parse<AdCategory>(r.GetString(3)),
                r.GetInt64(4),
                r.GetInt64(5),
                Time(r.GetString(6)),
                Time(r.GetString(7)),
                JsonSerializer.Deserialize<List<Creative>>(r.GetString(8), Json)!,
                JsonSerializer.Deserialize<Targeting>(r.GetString(9), Json)!,
                cap,
                r.GetInt64(12) == 1,
                r.GetInt64(13) == 1);
            rows.Add((line, r.GetInt32(14)));
        }

        return rows;
    }

    /// <summary>Inserts a new line item, or updates one when <paramref name="expectedVersion"/> matches. Returns the new version.</summary>
    public async Task<int> UpsertLineItemAsync(LineItem line, int? expectedVersion, DateTimeOffset now, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(line);
        await using var connection = await db.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        if (expectedVersion is null)
        {
            cmd.CommandText = """
                INSERT INTO line_items (id, advertiser, tier, category, cpm_pence, impression_goal, flight_start, flight_end,
                    creatives_json, targeting_json, cap_max, cap_window_min, first_in_break, active, version, updated_at)
                VALUES ($id, $adv, $tier, $cat, $cpm, $goal, $start, $end, $cr, $tg, $cmax, $cwin, $first, $active, 1, $now)
                ON CONFLICT (id) DO NOTHING
                """;
        }
        else
        {
            // Conditional update: the version check and the write are one statement, so two editors
            // cannot both succeed from the same starting version.
            cmd.CommandText = """
                UPDATE line_items SET advertiser = $adv, tier = $tier, category = $cat, cpm_pence = $cpm,
                    impression_goal = $goal, flight_start = $start, flight_end = $end, creatives_json = $cr,
                    targeting_json = $tg, cap_max = $cmax, cap_window_min = $cwin, first_in_break = $first,
                    active = $active, version = version + 1, updated_at = $now
                WHERE id = $id AND version = $expected
                """;
            cmd.Parameters.AddWithValue("$expected", expectedVersion.Value);
        }

        cmd.Parameters.AddWithValue("$id", line.Id);
        cmd.Parameters.AddWithValue("$adv", line.Advertiser);
        cmd.Parameters.AddWithValue("$tier", line.Tier.ToString());
        cmd.Parameters.AddWithValue("$cat", line.Category.ToString());
        cmd.Parameters.AddWithValue("$cpm", line.CpmPence);
        cmd.Parameters.AddWithValue("$goal", line.ImpressionGoal);
        cmd.Parameters.AddWithValue("$start", Text(line.FlightStart));
        cmd.Parameters.AddWithValue("$end", Text(line.FlightEnd));
        cmd.Parameters.AddWithValue("$cr", JsonSerializer.Serialize(line.Creatives, Json));
        cmd.Parameters.AddWithValue("$tg", JsonSerializer.Serialize(line.Targeting, Json));
        cmd.Parameters.AddWithValue("$cmax", (object?)line.Cap?.MaxImpressions ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$cwin", (object?)line.Cap?.WindowMinutes ?? DBNull.Value);
        cmd.Parameters.AddWithValue("$first", line.FirstInBreak ? 1 : 0);
        cmd.Parameters.AddWithValue("$active", line.Active ? 1 : 0);
        cmd.Parameters.AddWithValue("$now", Text(now));
        var changed = await cmd.ExecuteNonQueryAsync(ct);
        if (changed == 0)
        {
            if (expectedVersion is null)
            {
                throw new ConflictException($"Line item '{line.Id}' already exists.");
            }

            var current = await VersionAsync(connection, line.Id, ct)
                ?? throw new NotFoundException($"Line item '{line.Id}' does not exist.");
            throw new PreconditionFailedException($"Line item '{line.Id}' is at version {current}, not {expectedVersion}.");
        }

        return expectedVersion is null ? 1 : expectedVersion.Value + 1;
    }

    public async Task SaveDecisionsAsync(IReadOnlyList<(Decision Decision, string HouseholdId, DateTimeOffset At)> decisions, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(decisions);
        await using var connection = await db.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        await using var head = connection.CreateCommand();
        head.Transaction = tx;
        head.CommandText = """
            INSERT INTO decisions (decision_id, request_id, household_id, decided_at, pod_offered, pod_filled)
            VALUES ($id, $req, $hh, $at, $off, $fill) ON CONFLICT DO NOTHING
            """;
        var pId = head.Parameters.Add("$id", SqliteType.Text);
        var pReq = head.Parameters.Add("$req", SqliteType.Text);
        var pHh = head.Parameters.Add("$hh", SqliteType.Text);
        var pAt = head.Parameters.Add("$at", SqliteType.Text);
        var pOff = head.Parameters.Add("$off", SqliteType.Integer);
        var pFill = head.Parameters.Add("$fill", SqliteType.Integer);

        await using var slot = connection.CreateCommand();
        slot.Transaction = tx;
        slot.CommandText = """
            INSERT INTO decision_slots (decision_id, slot, line_item_id, creative_id, duration_seconds, price_millipence)
            VALUES ($id, $slot, $line, $cr, $dur, $price)
            """;
        var sId = slot.Parameters.Add("$id", SqliteType.Text);
        var sSlot = slot.Parameters.Add("$slot", SqliteType.Integer);
        var sLine = slot.Parameters.Add("$line", SqliteType.Text);
        var sCr = slot.Parameters.Add("$cr", SqliteType.Text);
        var sDur = slot.Parameters.Add("$dur", SqliteType.Integer);
        var sPrice = slot.Parameters.Add("$price", SqliteType.Integer);

        foreach (var (d, household, at) in decisions)
        {
            pId.Value = d.DecisionId;
            pReq.Value = d.RequestId;
            pHh.Value = household;
            pAt.Value = Text(at);
            pOff.Value = d.PodSecondsOffered;
            pFill.Value = d.PodSecondsFilled;
            if (await head.ExecuteNonQueryAsync(ct) == 0)
            {
                continue;
            }

            foreach (var ad in d.Ads)
            {
                sId.Value = d.DecisionId;
                sSlot.Value = ad.Slot;
                sLine.Value = ad.LineItemId;
                sCr.Value = ad.CreativeId;
                sDur.Value = ad.DurationSeconds;
                sPrice.Value = ad.PriceMillipence;
                await slot.ExecuteNonQueryAsync(ct);
            }
        }

        await tx.CommitAsync(ct);
    }

    /// <summary>
    /// Writes beacons in one transaction. Line and price are copied from the decision slot; the
    /// primary key turns a repeated beacon into a no-op that reports <see cref="BeaconWrite.Duplicate"/>.
    /// </summary>
    public async Task<IReadOnlyList<(string DecisionId, int Slot, string? LineItemId, BeaconWrite Outcome)>> SaveBeaconsAsync(
        IReadOnlyList<(string DecisionId, int Slot, bool Late)> beacons, DateTimeOffset now, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(beacons);
        await using var connection = await db.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        await using var lookup = connection.CreateCommand();
        lookup.Transaction = tx;
        lookup.CommandText = "SELECT line_item_id, price_millipence FROM decision_slots WHERE decision_id = $id AND slot = $slot";
        var lId = lookup.Parameters.Add("$id", SqliteType.Text);
        var lSlot = lookup.Parameters.Add("$slot", SqliteType.Integer);

        await using var insert = connection.CreateCommand();
        insert.Transaction = tx;
        insert.CommandText = """
            INSERT INTO impressions (decision_id, slot, line_item_id, price_millipence, received_at, late)
            VALUES ($id, $slot, $line, $price, $now, $late) ON CONFLICT DO NOTHING
            """;
        var iId = insert.Parameters.Add("$id", SqliteType.Text);
        var iSlot = insert.Parameters.Add("$slot", SqliteType.Integer);
        var iLine = insert.Parameters.Add("$line", SqliteType.Text);
        var iPrice = insert.Parameters.Add("$price", SqliteType.Integer);
        var iLate = insert.Parameters.Add("$late", SqliteType.Integer);
        insert.Parameters.AddWithValue("$now", Text(now));

        var results = new List<(string, int, string?, BeaconWrite)>(beacons.Count);
        foreach (var (decisionId, slotNo, late) in beacons)
        {
            lId.Value = decisionId;
            lSlot.Value = slotNo;
            string? line = null;
            long price = 0;
            await using (var r = await lookup.ExecuteReaderAsync(ct))
            {
                if (await r.ReadAsync(ct))
                {
                    line = r.GetString(0);
                    price = r.GetInt64(1);
                }
            }

            if (line is null)
            {
                results.Add((decisionId, slotNo, null, BeaconWrite.UnknownSlot));
                continue;
            }

            iId.Value = decisionId;
            iSlot.Value = slotNo;
            iLine.Value = line;
            iPrice.Value = price;
            iLate.Value = late ? 1 : 0;
            var inserted = await insert.ExecuteNonQueryAsync(ct) == 1;
            results.Add((decisionId, slotNo, line, inserted ? BeaconWrite.Inserted : BeaconWrite.Duplicate));
        }

        await tx.CommitAsync(ct);
        return results;
    }

    public async Task<IReadOnlyList<DeliveryRow>> DeliveryAsync(CancellationToken ct = default)
    {
        await using var connection = await db.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            SELECT l.id, COUNT(i.slot), COALESCE(SUM(i.price_millipence), 0), COALESCE(SUM(i.late), 0)
            FROM line_items AS l LEFT JOIN impressions AS i ON i.line_item_id = l.id
            GROUP BY l.id ORDER BY l.id
            """;
        var rows = new List<DeliveryRow>();
        await using var r = await cmd.ExecuteReaderAsync(ct);
        while (await r.ReadAsync(ct))
        {
            rows.Add(new DeliveryRow(r.GetString(0), r.GetInt64(1), r.GetInt64(2), r.GetInt64(3)));
        }

        return rows;
    }

    /// <summary>Recent breaks per household, used to rebuild frequency and ad-load history after a restart.</summary>
    public async Task<IReadOnlyList<(string HouseholdId, DateTimeOffset At, PlacedAd Ad)>> RecentSlotsAsync(DateTimeOffset since, CancellationToken ct = default)
    {
        await using var connection = await db.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            SELECT d.household_id, d.decided_at, s.slot, s.line_item_id, s.creative_id, s.duration_seconds, s.price_millipence
            FROM decisions AS d JOIN decision_slots AS s ON s.decision_id = d.decision_id
            WHERE d.decided_at >= $since ORDER BY d.decided_at
            """;
        cmd.Parameters.AddWithValue("$since", Text(since));
        var rows = new List<(string, DateTimeOffset, PlacedAd)>();
        await using var r = await cmd.ExecuteReaderAsync(ct);
        while (await r.ReadAsync(ct))
        {
            rows.Add((r.GetString(0), Time(r.GetString(1)), new PlacedAd(r.GetInt32(2), r.GetString(3), string.Empty, r.GetString(4), r.GetInt32(5), Tier.Standard, r.GetInt64(6))));
        }

        return rows;
    }

    public async Task<StoredDecision?> DecisionAsync(string decisionId, CancellationToken ct = default)
    {
        await using var connection = await db.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            SELECT d.request_id, d.household_id, d.decided_at, d.pod_offered, d.pod_filled,
                   s.slot, s.line_item_id, s.creative_id, s.duration_seconds, s.price_millipence, i.slot IS NOT NULL
            FROM decisions AS d
            LEFT JOIN decision_slots AS s ON s.decision_id = d.decision_id
            LEFT JOIN impressions AS i ON i.decision_id = s.decision_id AND i.slot = s.slot
            WHERE d.decision_id = $id ORDER BY s.slot
            """;
        cmd.Parameters.AddWithValue("$id", decisionId);
        StoredDecision? head = null;
        var slots = new List<StoredSlot>();
        await using var r = await cmd.ExecuteReaderAsync(ct);
        while (await r.ReadAsync(ct))
        {
            head ??= new StoredDecision(decisionId, r.GetString(0), r.GetString(1), Time(r.GetString(2)), r.GetInt32(3), r.GetInt32(4), slots);
            if (!r.IsDBNull(5))
            {
                slots.Add(new StoredSlot(r.GetInt32(5), r.GetString(6), r.GetString(7), r.GetInt32(8), r.GetInt64(9), r.GetInt64(10) == 1));
            }
        }

        return head;
    }

    private static async Task<int?> VersionAsync(SqliteConnection connection, string id, CancellationToken ct)
    {
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "SELECT version FROM line_items WHERE id = $id";
        cmd.Parameters.AddWithValue("$id", id);
        var value = await cmd.ExecuteScalarAsync(ct);
        return value is null ? null : Convert.ToInt32(value, CultureInfo.InvariantCulture);
    }

    internal static string Text(DateTimeOffset t) => t.ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ss.fffZ", CultureInfo.InvariantCulture);

    internal static DateTimeOffset Time(string s) => DateTimeOffset.Parse(s, CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal);
}
