using System.Globalization;
using System.Reflection;
using Cgt.Domain;
using Microsoft.Data.Sqlite;

namespace Cgt.Application;

public sealed record Investor(string Id, string Name, string Adviser, decimal LossesBroughtForward);

public sealed record FiledVersion(int Version, DateOnly AsAt, string InputHash, string Body);

/// <summary>SQLite storage. Each method opens its own pooled connection; writers take the lock first with BEGIN IMMEDIATE.</summary>
public sealed class SqliteStore(string connectionString)
{
    public void Migrate()
    {
        using var connection = Open();
        Execute(connection, null, "PRAGMA journal_mode = WAL");
        using var transaction = connection.BeginTransaction(deferred: false);
        Execute(connection, transaction, "CREATE TABLE IF NOT EXISTS schema_version (name TEXT PRIMARY KEY) STRICT");
        var assembly = Assembly.GetExecutingAssembly();
        foreach (var name in assembly.GetManifestResourceNames().Where(n => n.EndsWith(".sql", StringComparison.Ordinal)).Order(StringComparer.Ordinal))
        {
            if (Execute(connection, transaction, "INSERT OR IGNORE INTO schema_version VALUES ($name)", ("$name", name)) == 1)
            {
                using var reader = new StreamReader(assembly.GetManifestResourceStream(name)!);
                Execute(connection, transaction, reader.ReadToEnd());
            }
        }

        transaction.Commit();
    }

    public bool AddInvestor(Investor investor)
    {
        using var connection = Open();
        return Execute(
            connection,
            null,
            "INSERT OR IGNORE INTO investors VALUES ($id, $name, $adviser, $losses)",
            ("$id", investor.Id),
            ("$name", investor.Name),
            ("$adviser", investor.Adviser),
            ("$losses", Pence(investor.LossesBroughtForward))) == 1;
    }

    public Investor? FindInvestor(string id)
    {
        using var connection = Open();
        return Query(
            connection,
            "SELECT id, name, adviser, losses_brought_forward_pence FROM investors WHERE id = $id",
            r => new Investor(r.GetString(0), r.GetString(1), r.GetString(2), r.GetInt64(3) / 100m),
            ("$id", id)).FirstOrDefault();
    }

    /// <summary>
    /// Adds trades that are new and skips ones already loaded with the same details. The same reference with different
    /// details is refused. <paramref name="check"/> sees the ledger as it would be and can throw to undo everything.
    /// </summary>
    public int AddTrades(string investor, IReadOnlyList<Trade> trades, Action<Ledger> check)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction(deferred: false);
        var existing = ReadTrades(connection, investor, includeVoid: true).ToDictionary(t => t.Id, StringComparer.Ordinal);
        var clashes = trades.Where(t => existing.TryGetValue(t.Id, out var old) && old != t).Select(t => $"{t.Id} was loaded before with different details").ToList();
        if (clashes.Count > 0)
        {
            throw new ImportException(clashes);
        }

        var fresh = trades.Where(t => !existing.ContainsKey(t.Id)).ToList();
        foreach (var trade in fresh)
        {
            Execute(
                connection,
                transaction,
                "INSERT INTO trades VALUES ($investor, $id, $account, $wrapper, $kind, $security, $date, $quantity, $value, $costs)",
                ("$investor", investor),
                ("$id", trade.Id),
                ("$account", trade.Account),
                ("$wrapper", trade.Wrapper.ToString()),
                ("$kind", trade.Kind.ToString()),
                ("$security", trade.Security),
                ("$date", Iso(trade.Date)),
                ("$quantity", trade.Quantity.ToDecimal(10).ToString(CultureInfo.InvariantCulture)),
                ("$value", Pence(trade.Value)),
                ("$costs", Pence(trade.Costs)));
        }

        check(ReadLedger(connection, investor));
        transaction.Commit();
        return fresh.Count;
    }

    public void VoidTrade(string investor, string tradeId, string reason, string by, Action<Ledger> check)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction(deferred: false);
        if (Query(connection, "SELECT 1 FROM trades WHERE investor = $i AND id = $t", r => r.GetInt32(0), ("$i", investor), ("$t", tradeId)).Count == 0)
        {
            throw new CgtException($"There is no trade {tradeId}.");
        }

        Execute(connection, transaction, "INSERT OR IGNORE INTO voids VALUES ($i, $t, $reason, $by)", ("$i", investor), ("$t", tradeId), ("$reason", reason), ("$by", by));
        check(ReadLedger(connection, investor));
        transaction.Commit();
    }

    public bool AddAction(CorporateAction action)
    {
        using var connection = Open();
        var (kind, newShares, oldShares, perShare) = action switch
        {
            ShareSplit s => ("split", (object?)s.NewShares, (object?)s.OldShares, (object?)null),
            NotionalDistribution d => ("distribution", null, null, d.PerShare.ToString(CultureInfo.InvariantCulture)),
            CapitalReturn c => ("capital-return", null, null, c.PerShare.ToString(CultureInfo.InvariantCulture)),
            _ => throw new CgtException("Unknown kind of corporate action."),
        };
        return Execute(
            connection,
            null,
            "INSERT OR IGNORE INTO corporate_actions VALUES ($security, $date, $kind, $new, $old, $per)",
            ("$security", action.Security),
            ("$date", Iso(action.Date)),
            ("$kind", kind),
            ("$new", newShares),
            ("$old", oldShares),
            ("$per", perShare)) == 1;
    }

    public void SetIncome(string investor, TaxYear year, decimal income)
    {
        using var connection = Open();
        Execute(
            connection,
            null,
            "INSERT INTO incomes VALUES ($i, $y, $p) ON CONFLICT DO UPDATE SET income_pence = excluded.income_pence",
            ("$i", investor),
            ("$y", year.StartYear),
            ("$p", Pence(income)));
    }

    public IReadOnlyDictionary<TaxYear, decimal> Incomes(string investor)
    {
        using var connection = Open();
        return Query(connection, "SELECT tax_year, income_pence FROM incomes WHERE investor = $i", r => (Year: new TaxYear(r.GetInt32(0)), Income: r.GetInt64(1) / 100m), ("$i", investor))
            .ToDictionary(x => x.Year, x => x.Income);
    }

    public Ledger Ledger(string investor)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction(deferred: true); // one snapshot for both reads
        return ReadLedger(connection, investor);
    }

    public FiledVersion? LatestFiled(string investor, TaxYear year)
    {
        using var connection = Open();
        return ReadLatestFiled(connection, investor, year);
    }

    /// <summary>Keeps a new version only when something has changed since the last one.</summary>
    public (FiledVersion Filed, bool IsNew) File(string investor, TaxYear year, DateOnly asAt, string inputHash, string body)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction(deferred: false);
        var latest = ReadLatestFiled(connection, investor, year);
        if (latest?.InputHash == inputHash)
        {
            return (latest, false);
        }

        var next = new FiledVersion((latest?.Version ?? 0) + 1, asAt, inputHash, body);
        Execute(
            connection,
            transaction,
            "INSERT INTO filed VALUES ($i, $y, $v, $a, $h, $b)",
            ("$i", investor),
            ("$y", year.StartYear),
            ("$v", next.Version),
            ("$a", Iso(asAt)),
            ("$h", inputHash),
            ("$b", body));
        transaction.Commit();
        return (next, true);
    }

    private static FiledVersion? ReadLatestFiled(SqliteConnection connection, string investor, TaxYear year) => Query(
        connection,
        "SELECT version, as_at, input_hash, body FROM filed WHERE investor = $i AND tax_year = $y ORDER BY version DESC LIMIT 1",
        r => new FiledVersion(r.GetInt32(0), Date(r.GetString(1)), r.GetString(2), r.GetString(3)),
        ("$i", investor),
        ("$y", year.StartYear)).FirstOrDefault();

    private static Ledger ReadLedger(SqliteConnection connection, string investor)
    {
        var trades = ReadTrades(connection, investor, includeVoid: false);
        var actions = Query(
            connection,
            """
            SELECT security, action_date, kind, new_shares, old_shares, per_share FROM corporate_actions
            WHERE security IN (SELECT security FROM trades WHERE investor = $i) ORDER BY action_date, security, kind
            """,
            ToAction,
            ("$i", investor));
        return new Ledger(trades, actions);
    }

    private static CorporateAction ToAction(SqliteDataReader r)
    {
        var (security, date) = (r.GetString(0), Date(r.GetString(1)));
        return r.GetString(2) switch
        {
            "split" => new ShareSplit(security, date, r.GetInt32(3), r.GetInt32(4)),
            "distribution" => new NotionalDistribution(security, date, decimal.Parse(r.GetString(5), CultureInfo.InvariantCulture)),
            _ => new CapitalReturn(security, date, decimal.Parse(r.GetString(5), CultureInfo.InvariantCulture)),
        };
    }

    private static List<Trade> ReadTrades(SqliteConnection connection, string investor, bool includeVoid) => Query(
        connection,
        """
        SELECT id, account, wrapper, kind, security, trade_date, quantity, value_pence, costs_pence FROM trades AS t
        WHERE investor = $i
          AND ($all OR NOT EXISTS (SELECT 1 FROM voids AS v WHERE v.investor = t.investor AND v.trade_id = t.id))
        ORDER BY trade_date, id
        """,
        r => new Trade(
            r.GetString(0),
            r.GetString(1),
            Enum.Parse<Wrapper>(r.GetString(2)),
            Enum.Parse<TradeKind>(r.GetString(3)),
            r.GetString(4),
            Date(r.GetString(5)),
            Quantity.From(decimal.Parse(r.GetString(6), CultureInfo.InvariantCulture)),
            r.GetInt64(7) / 100m,
            r.GetInt64(8) / 100m),
        ("$i", investor),
        ("$all", includeVoid ? 1 : 0));

    private static long Pence(decimal pounds) => decimal.ToInt64(pounds * 100m);

    private static string Iso(DateOnly date) => date.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);

    private static DateOnly Date(string text) => DateOnly.ParseExact(text, "yyyy-MM-dd", CultureInfo.InvariantCulture);

    private static int Execute(SqliteConnection connection, SqliteTransaction? transaction, string sql, params (string Name, object? Value)[] parameters)
    {
        using var command = Command(connection, sql, parameters);
        command.Transaction = transaction;
        return command.ExecuteNonQuery();
    }

    private static List<T> Query<T>(SqliteConnection connection, string sql, Func<SqliteDataReader, T> map, params (string Name, object? Value)[] parameters)
    {
        using var command = Command(connection, sql, parameters);
        using var reader = command.ExecuteReader();
        var rows = new List<T>();
        while (reader.Read())
        {
            rows.Add(map(reader));
        }

        return rows;
    }

#pragma warning disable CA2100 // every statement in this class is a constant or an embedded migration; values are always parameters
    private static SqliteCommand Command(SqliteConnection connection, string sql, (string Name, object? Value)[] parameters)
    {
        var command = connection.CreateCommand();
        command.CommandText = sql;
        foreach (var (name, value) in parameters)
        {
            command.Parameters.AddWithValue(name, value ?? DBNull.Value);
        }

        return command;
    }
#pragma warning restore CA2100

    private SqliteConnection Open()
    {
        var connection = new SqliteConnection(connectionString);
        connection.Open();
        Execute(connection, null, "PRAGMA foreign_keys = ON; PRAGMA busy_timeout = 5000;");
        return connection;
    }
}
