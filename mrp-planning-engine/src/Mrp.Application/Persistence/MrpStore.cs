using System.Globalization;
using Microsoft.Data.Sqlite;
using Mrp.Domain;

namespace Mrp.Application.Persistence;

/// <summary>A stored run, as listed by the API.</summary>
public sealed record RunSummary(
    long Id,
    DateTimeOffset StartedAt,
    RunMode Mode,
    DateOnly HorizonStart,
    int Weeks,
    long InputVersion,
    int ItemsReplanned,
    int PlannedOrders,
    decimal PlannedValue,
    int Messages,
    double ElapsedMs);

/// <summary>A planned order as stored, with its firming status.</summary>
public sealed record StoredPlannedOrder(
    long RunId,
    string Id,
    string Item,
    Sourcing Sourcing,
    decimal Quantity,
    DateOnly ReceiptDate,
    DateOnly ReleaseDate,
    bool ReleasePastDue,
    decimal Value,
    string Status,
    string? FirmedAs);

/// <summary>
/// SQLite persistence. Decimals are stored as invariant text so quantities and pounds round-trip
/// exactly; dates as ISO-8601 so they sort as text.
/// </summary>
public sealed class MrpStore(Database database)
{
    private static readonly CultureInfo Inv = CultureInfo.InvariantCulture;
    private static readonly string[] OrderParameters = ["$r", "$id", "$i", "$s", "$q", "$rd", "$rel", "$pd", "$v"];

    public async Task<bool> IsEmptyAsync(CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return Convert.ToInt64(await Scalar(c, null, "SELECT COUNT(*) FROM items", ct), Inv) == 0;
    }

    /// <summary>Loads the master data and transactions in one consistent read.</summary>
    public async Task<(PlanningInputs Inputs, long Version)> LoadAsync(PlanningSettings settings, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await c.BeginTransactionAsync(ct);
        var items = await Read(c, tx, "SELECT code, description, sourcing, lead_days, on_hand, allocated, safety_stock, unit_cost, lot_policy FROM items", r =>
            new Item(r.GetString(0), r.GetString(1), Enum.Parse<Sourcing>(r.GetString(2)), r.GetInt32(3), Dec(r, 4), Dec(r, 5), Dec(r, 6), Dec(r, 7), LotPolicy.Parse(r.GetString(8))), ct);
        var bom = await Read(c, tx, "SELECT parent, component, quantity_per, scrap_rate, effective_from, effective_to FROM bom_lines", r =>
            new BomLine(r.GetString(0), r.GetString(1), Dec(r, 2), Dec(r, 3), OptDate(r, 4), OptDate(r, 5)), ct);
        var demands = await Read(c, tx, "SELECT id, item, due, quantity, kind FROM demands", r =>
            new Demand(r.GetString(0), r.GetString(1), Date(r, 2), Dec(r, 3), Enum.Parse<DemandKind>(r.GetString(4))), ct);
        var receipts = await Read(c, tx, "SELECT id, item, due, quantity FROM receipts", r =>
            new ScheduledReceipt(r.GetString(0), r.GetString(1), Date(r, 2), Dec(r, 3)), ct);
        var centres = await Read(c, tx, "SELECT code, description, hours_per_day, efficiency FROM work_centres", r =>
            new WorkCentre(r.GetString(0), r.GetString(1), Dec(r, 2), Dec(r, 3)), ct);
        var ops = await Read(c, tx, "SELECT item, sequence, work_centre, setup_hours, run_hours FROM operations", r =>
            new Operation(r.GetString(0), r.GetInt32(1), r.GetString(2), Dec(r, 3), Dec(r, 4)), ct);
        var version = Convert.ToInt64(await Scalar(c, tx, "SELECT COALESCE(MAX(id), 0) FROM input_changes", ct), Inv);
        await tx.CommitAsync(ct);
        return (new PlanningInputs(items, bom, demands, receipts, centres, ops, settings), version);
    }

    public async Task<long> InputVersionAsync(CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return Convert.ToInt64(await Scalar(c, null, "SELECT COALESCE(MAX(id), 0) FROM input_changes", ct), Inv);
    }

    /// <summary>Items whose demand, supply or stock changed after <paramref name="sinceVersion"/>.</summary>
    public async Task<IReadOnlyList<string>> ChangedItemsAsync(long sinceVersion, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return await Read(c, null, "SELECT DISTINCT item FROM input_changes WHERE id > $v ORDER BY item", r => r.GetString(0), ct, ("$v", sinceVersion));
    }

    /// <summary>Writes a whole data set in one transaction (used for the demo seed and by tests).</summary>
    public async Task SeedAsync(PlanningInputs data, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(data);
        await using var c = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await c.BeginTransactionAsync(ct);
        foreach (var i in data.Items)
        {
            await Exec(c, tx, "INSERT INTO items VALUES ($c, $d, $s, $l, $oh, $al, $ss, $uc, $lot)", ct,
                ("$c", i.Code), ("$d", i.Description), ("$s", i.Sourcing.ToString()), ("$l", i.LeadTimeDays), ("$oh", Txt(i.OnHand)),
                ("$al", Txt(i.Allocated)), ("$ss", Txt(i.SafetyStock)), ("$uc", Txt(i.UnitCost)), ("$lot", i.Lot.Format()));
        }

        foreach (var w in data.WorkCentres)
        {
            await Exec(c, tx, "INSERT INTO work_centres VALUES ($c, $d, $h, $e)", ct, ("$c", w.Code), ("$d", w.Description), ("$h", Txt(w.HoursPerDay)), ("$e", Txt(w.Efficiency)));
        }

        foreach (var l in data.Bom)
        {
            await Exec(c, tx, "INSERT INTO bom_lines VALUES ($p, $c, $q, $s, $f, $t)", ct,
                ("$p", l.Parent), ("$c", l.Component), ("$q", Txt(l.QuantityPer)), ("$s", Txt(l.ScrapRate)), ("$f", DateTxt(l.EffectiveFrom)), ("$t", DateTxt(l.EffectiveTo)));
        }

        foreach (var o in data.Routings)
        {
            await Exec(c, tx, "INSERT INTO operations VALUES ($i, $s, $w, $su, $r)", ct,
                ("$i", o.Item), ("$s", o.Sequence), ("$w", o.WorkCentre), ("$su", Txt(o.SetupHours)), ("$r", Txt(o.RunHoursPerUnit)));
        }

        foreach (var d in data.Demands)
        {
            await InsertDemand(c, tx, d, ct);
        }

        foreach (var r in data.Receipts)
        {
            await Exec(c, tx, "INSERT INTO receipts VALUES ($id, $i, $d, $q)", ct, ("$id", r.Id), ("$i", r.Item), ("$d", DateTxt(r.Due)), ("$q", Txt(r.Quantity)));
        }

        await tx.CommitAsync(ct);
    }

    public async Task<bool> ItemExistsAsync(string code, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return await Scalar(c, null, "SELECT 1 FROM items WHERE code = $c", ct, ("$c", code)) is not null;
    }

    public async Task<IReadOnlyList<Item>> ItemsAsync(string? search, int offset, int limit, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return await Read(
            c,
            null,
            "SELECT code, description, sourcing, lead_days, on_hand, allocated, safety_stock, unit_cost, lot_policy FROM items WHERE $q IS NULL OR code LIKE $q OR description LIKE $q ORDER BY code LIMIT $l OFFSET $o",
            r => new Item(r.GetString(0), r.GetString(1), Enum.Parse<Sourcing>(r.GetString(2)), r.GetInt32(3), Dec(r, 4), Dec(r, 5), Dec(r, 6), Dec(r, 7), LotPolicy.Parse(r.GetString(8))),
            ct,
            ("$q", search is null ? null : $"%{search}%"),
            ("$l", limit),
            ("$o", offset));
    }

    /// <summary>Inserts a demand; returns false if the id is already taken.</summary>
    public async Task<bool> AddDemandAsync(Demand demand, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        try
        {
            await InsertDemand(c, null, demand, ct);
            return true;
        }
        catch (SqliteException e) when (e.SqliteErrorCode == 19 && e.Message.Contains("UNIQUE", StringComparison.Ordinal))
        {
            return false;
        }
    }

    public async Task<bool> DeleteDemandAsync(string id, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return await Exec(c, null, "DELETE FROM demands WHERE id = $id", ct, ("$id", id)) == 1;
    }

    public async Task<bool> SetStockAsync(string item, decimal onHand, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return await Exec(c, null, "UPDATE items SET on_hand = $q WHERE code = $c", ct, ("$q", Txt(onHand)), ("$c", item)) == 1;
    }

    /// <summary>Stores a run and its orders and messages atomically; returns the new run id.</summary>
    public async Task<long> SaveRunAsync(MrpResult result, long inputVersion, DateTimeOffset startedAt, double elapsedMs, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(result);
        await using var c = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await c.BeginTransactionAsync(ct);
        await Exec(c, tx, "INSERT INTO mrp_runs (started_at, mode, horizon_start, weeks, input_version, firm_version, items_replanned, planned_orders, planned_value, messages, elapsed_ms) VALUES ($s, $m, $h, $w, $v, $v, $r, $po, $pv, $msg, $e)", ct,
            ("$s", startedAt.ToString("O", Inv)), ("$m", result.Mode.ToString()), ("$h", DateTxt(result.Settings.Start)), ("$w", result.Settings.Weeks), ("$v", inputVersion),
            ("$r", result.ItemsReplanned), ("$po", result.PlannedOrders.Count), ("$pv", Txt(result.PlannedValue)), ("$msg", result.Messages.Count), ("$e", elapsedMs));
        var runId = Convert.ToInt64(await Scalar(c, tx, "SELECT last_insert_rowid()", ct), Inv);

        await using (var cmd = c.CreateCommand())
        {
            cmd.Transaction = tx;
            cmd.CommandText = "INSERT INTO planned_orders (run_id, id, item, sourcing, quantity, receipt_date, release_date, past_due, value) VALUES ($r, $id, $i, $s, $q, $rd, $rel, $pd, $v)";
            var p = OrderParameters.Select(n => cmd.Parameters.Add(n, SqliteType.Text)).ToArray();
            await cmd.PrepareAsync(ct);
            foreach (var o in result.PlannedOrders)
            {
                p[0].Value = runId;
                p[1].Value = o.Id;
                p[2].Value = o.Item;
                p[3].Value = o.Sourcing.ToString();
                p[4].Value = Txt(o.Quantity);
                p[5].Value = DateTxt(o.ReceiptDate);
                p[6].Value = DateTxt(o.ReleaseDate);
                p[7].Value = o.ReleasePastDue ? 1 : 0;
                p[8].Value = Txt(o.Value);
                await cmd.ExecuteNonQueryAsync(ct);
            }
        }

        var seq = 0;
        foreach (var m in result.Messages)
        {
            await Exec(c, tx, "INSERT INTO action_messages VALUES ($r, $s, $k, $i, $ref, $q, $cd, $sd, $t)", ct,
                ("$r", runId), ("$s", seq++), ("$k", m.Kind.ToString()), ("$i", m.Item), ("$ref", m.Reference), ("$q", Txt(m.Quantity)),
                ("$cd", DateTxt(m.CurrentDate)), ("$sd", DateTxt(m.SuggestedDate)), ("$t", m.Text));
        }

        await tx.CommitAsync(ct);
        return runId;
    }

    public async Task<RunSummary?> RunAsync(long id, CancellationToken ct = default) =>
        await RunsAsync(id, 1, ct) is [var run, ..] ? run : null;

    public async Task<IReadOnlyList<RunSummary>> RunsAsync(long? id, int limit, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return await Read(
            c,
            null,
            "SELECT id, started_at, mode, horizon_start, weeks, input_version, items_replanned, planned_orders, planned_value, messages, elapsed_ms FROM mrp_runs WHERE $id IS NULL OR id = $id ORDER BY id DESC LIMIT $l",
            r => new RunSummary(r.GetInt64(0), DateTimeOffset.Parse(r.GetString(1), Inv), Enum.Parse<RunMode>(r.GetString(2)), Date(r, 3), r.GetInt32(4), r.GetInt64(5), r.GetInt32(6), r.GetInt32(7), Dec(r, 8), r.GetInt32(9), r.GetDouble(10)),
            ct,
            ("$id", id),
            ("$l", limit));
    }

    public async Task<IReadOnlyList<StoredPlannedOrder>> PlannedOrdersAsync(long runId, string? item, Sourcing? sourcing, bool? pastDue, int offset, int limit, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return await Read(
            c,
            null,
            """
            SELECT run_id, id, item, sourcing, quantity, receipt_date, release_date, past_due, value, status, firmed_as
            FROM planned_orders
            WHERE run_id = $r AND ($i IS NULL OR item = $i) AND ($s IS NULL OR sourcing = $s) AND ($pd IS NULL OR past_due = $pd)
            ORDER BY release_date, id LIMIT $l OFFSET $o
            """,
            MapOrder,
            ct,
            ("$r", runId),
            ("$i", item),
            ("$s", sourcing?.ToString()),
            ("$pd", pastDue is null ? null : pastDue.Value ? 1 : 0),
            ("$l", limit),
            ("$o", offset));
    }

    public async Task<IReadOnlyList<ActionMessage>> MessagesAsync(long runId, ExceptionKind? kind, string? item, int offset, int limit, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        return await Read(
            c,
            null,
            "SELECT kind, item, reference, quantity, due_date, suggested_date, text FROM action_messages WHERE run_id = $r AND ($k IS NULL OR kind = $k) AND ($i IS NULL OR item = $i) ORDER BY seq LIMIT $l OFFSET $o",
            r => new ActionMessage(Enum.Parse<ExceptionKind>(r.GetString(0)), r.GetString(1), r.GetString(2), Dec(r, 3), OptDate(r, 4), OptDate(r, 5), r.GetString(6)),
            ct,
            ("$r", runId),
            ("$k", kind?.ToString()),
            ("$i", item),
            ("$l", limit),
            ("$o", offset));
    }

    /// <summary>
    /// Turns a planned order into a real scheduled receipt. Runs under <c>BEGIN IMMEDIATE</c> so two
    /// planners cannot firm against a plan that the other has just made stale.
    /// </summary>
    public async Task<StoredPlannedOrder> FirmAsync(long runId, string orderId, CancellationToken ct = default)
    {
        await using var c = await database.OpenAsync(ct);
        await Exec(c, null, "BEGIN IMMEDIATE", ct);
        try
        {
            var latest = Convert.ToInt64(await Scalar(c, null, "SELECT COALESCE(MAX(id), 0) FROM mrp_runs", ct), Inv);
            if (latest != runId)
            {
                throw new ConflictException($"Run {runId} is not the latest plan (run {latest} is). Firm from the latest run.");
            }

            var version = Convert.ToInt64(await Scalar(c, null, "SELECT COALESCE(MAX(id), 0) FROM input_changes", ct), Inv);
            var expected = Convert.ToInt64(await Scalar(c, null, "SELECT firm_version FROM mrp_runs WHERE id = $r", ct, ("$r", runId)), Inv);
            if (version != expected)
            {
                throw new ConflictException("Demand, stock or supply changed after this plan was made. Run MRP again before firming.");
            }

            var orders = await Read(c, null, "SELECT run_id, id, item, sourcing, quantity, receipt_date, release_date, past_due, value, status, firmed_as FROM planned_orders WHERE run_id = $r AND id = $id", MapOrder, ct, ("$r", runId), ("$id", orderId));
            var order = orders.Count == 1 ? orders[0] : throw new NotFoundException($"Planned order {orderId} is not in run {runId}.");
            if (order.Status == "Firmed")
            {
                throw new ConflictException($"Planned order {orderId} was already firmed as {order.FirmedAs}.");
            }

            var prefix = order.Sourcing == Sourcing.Buy ? "PO" : "WO";
            var next = Convert.ToInt64(await Scalar(c, null, "SELECT COUNT(*) FROM receipts WHERE id LIKE $p", ct, ("$p", $"{prefix}-F%")), Inv) + 1;
            var receiptId = $"{prefix}-F{next.ToString("D5", Inv)}";
            await Exec(c, null, "INSERT INTO receipts VALUES ($id, $i, $d, $q)", ct, ("$id", receiptId), ("$i", order.Item), ("$d", DateTxt(order.ReceiptDate)), ("$q", Txt(order.Quantity)));
            await Exec(c, null, "UPDATE planned_orders SET status = 'Firmed', firmed_as = $f WHERE run_id = $r AND id = $id", ct, ("$f", receiptId), ("$r", runId), ("$id", orderId));
            await Exec(c, null, "UPDATE mrp_runs SET firm_version = (SELECT MAX(id) FROM input_changes) WHERE id = $r", ct, ("$r", runId));
            await Exec(c, null, "COMMIT", ct);
            return order with { Status = "Firmed", FirmedAs = receiptId };
        }
        catch
        {
            await Exec(c, null, "ROLLBACK", CancellationToken.None);
            throw;
        }
    }

    private static StoredPlannedOrder MapOrder(SqliteDataReader r) =>
        new(r.GetInt64(0), r.GetString(1), r.GetString(2), Enum.Parse<Sourcing>(r.GetString(3)), Dec(r, 4), Date(r, 5), Date(r, 6), r.GetInt64(7) == 1, Dec(r, 8), r.GetString(9), r.IsDBNull(10) ? null : r.GetString(10));

    private static Task<int> InsertDemand(SqliteConnection c, SqliteTransaction? tx, Demand d, CancellationToken ct) =>
        Exec(c, tx, "INSERT INTO demands VALUES ($id, $i, $d, $q, $k)", ct, ("$id", d.Id), ("$i", d.Item), ("$d", DateTxt(d.Due)), ("$q", Txt(d.Quantity)), ("$k", d.Kind.ToString()));

    private static string Txt(decimal value) => value.ToString(Inv);

    private static string? DateTxt(DateOnly? date) => date?.ToString("yyyy-MM-dd", Inv);

    private static decimal Dec(SqliteDataReader r, int i) => decimal.Parse(r.GetString(i), NumberStyles.Number, Inv);

    private static DateOnly Date(SqliteDataReader r, int i) => DateOnly.ParseExact(r.GetString(i), "yyyy-MM-dd", Inv);

    private static DateOnly? OptDate(SqliteDataReader r, int i) => r.IsDBNull(i) ? null : Date(r, i);

    private static async Task<int> Exec(SqliteConnection c, SqliteTransaction? tx, string sql, CancellationToken ct, params (string Name, object? Value)[] args)
    {
        await using var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        foreach (var (name, value) in args)
        {
            cmd.Parameters.AddWithValue(name, value ?? DBNull.Value);
        }

        return await cmd.ExecuteNonQueryAsync(ct);
    }

    private static async Task<object?> Scalar(SqliteConnection c, SqliteTransaction? tx, string sql, CancellationToken ct, params (string Name, object? Value)[] args)
    {
        await using var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        foreach (var (name, value) in args)
        {
            cmd.Parameters.AddWithValue(name, value ?? DBNull.Value);
        }

        return await cmd.ExecuteScalarAsync(ct);
    }

    private static async Task<List<T>> Read<T>(SqliteConnection c, SqliteTransaction? tx, string sql, Func<SqliteDataReader, T> map, CancellationToken ct, params (string Name, object? Value)[] args)
    {
        await using var cmd = c.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        foreach (var (name, value) in args)
        {
            cmd.Parameters.AddWithValue(name, value ?? DBNull.Value);
        }

        var list = new List<T>();
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        while (await reader.ReadAsync(ct))
        {
            list.Add(map(reader));
        }

        return list;
    }
}
