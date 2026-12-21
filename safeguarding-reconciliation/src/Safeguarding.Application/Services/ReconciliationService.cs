using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging;
using Safeguarding.Application.Persistence;
using Safeguarding.Domain;
using Safeguarding.Domain.Matching;

namespace Safeguarding.Application.Services;

public sealed record RunSummary(
    long Id, DateOnly Day, int Version, string InputDigest, Position Position, string RunBy, string RunAt);

public sealed record AutomaticMatch(MatchRule Rule, IReadOnlyList<string> CashEntries, IReadOnlyList<string> BankRefs);

/// <summary>
/// Runs one day's reconciliation. A run is a function of its inputs: ask again with nothing new and the stored run
/// comes back; ask again after a late file or an approved manual match and a new version is written beside the old.
/// </summary>
public sealed partial class ReconciliationService(
    Database database, UkCalendar calendar, MatchingOptions options, TimeProvider clock,
    ILogger<ReconciliationService> logger)
{
    private const string RunColumns =
        """
        id, day, version, input_digest, owed, overdrawn, in_credit, overdrawn_count, cashbook_balance, bank_balance,
        not_banked, not_left, unexplained_in, unexplained_out, run_by, run_at
        """;

    public RunSummary Run(DateOnly day, string person) => database.Write(connection =>
    {
        CheckReady(connection, day);
        var digest = Digest(connection, day);
        if (Find(connection, day) is { } existing && existing.InputDigest == digest)
        {
            return existing;
        }

        var result = new MatchEngine(calendar, options).Match(OpenCash(connection, day), OpenBank(connection, day));
        var position = Position.Build(
            Requirement.From(connection.Query(
                "SELECT sum(pence) FROM customer_entries WHERE day <= $d GROUP BY customer",
                r => r.GetInt64(0), ("$d", day.Iso()))),
            connection.Scalar<long>("SELECT coalesce(sum(pence), 0) FROM cash_items WHERE day <= $d", ("$d", day.Iso())),
            connection.Scalar<long>(
                "SELECT coalesce(sum(closing), 0) FROM files WHERE kind = 'statement' AND day = $d", ("$d", day.Iso())),
            result.OpenCash,
            result.OpenBank);
        if (!position.Proves)
        {
            throw new InvalidOperationException($"The proof failed for {day.Iso()}. The run was not saved.");
        }

        var id = Save(connection, day, digest, position, result, person);
        SaveBreaks(connection, id, day, result);
        LogRun(day, result.Groups.Count, result.OpenCash.Count + result.OpenBank.Count, position.Surplus);
        return Find(connection, day)!;
    });

    public RunSummary Get(DateOnly day, int? version = null)
    {
        using var connection = database.Open();
        return Find(connection, day, version)
            ?? throw SafeguardingException.NotFound($"There is no such run for {day.Iso()}.");
    }

    public IReadOnlyList<RunSummary> History(DateOnly day)
    {
        using var connection = database.Open();
        return connection.Query(
            $"SELECT {RunColumns} FROM runs WHERE day = $d ORDER BY version", ReadRun, ("$d", day.Iso()));
    }

    /// <summary>Newest and most serious first, a page at a time.</summary>
    public (IReadOnlyList<Break> Items, int Total) Breaks(
        DateOnly day, BreakKind? kind, int minAge, int page, int pageSize)
    {
        var run = Get(day);
        using var connection = database.Open();
        const string where = "FROM breaks WHERE run_id = $r AND age_days >= $a AND ($k IS NULL OR kind = $k)";
        (string, object?)[] filter = [("$r", run.Id), ("$a", minAge), ("$k", kind?.ToString())];
        var total = connection.Scalar<long>($"SELECT count(*) {where}", filter);
        var items = connection.Query(
            $"""
            SELECT side, item_id, account, kind, pence, age_days, reference, note {where}
            ORDER BY position LIMIT $n OFFSET $o
            """,
            r => new Break(
                Enum.Parse<Side>(r.GetString(0)), r.GetInt64(1), r.GetString(2), Enum.Parse<BreakKind>(r.GetString(3)),
                r.GetInt64(4), r.GetInt32(5), r.GetString(6), r.GetString(7)),
            [.. filter, ("$n", pageSize), ("$o", (page - 1) * pageSize)]);
        return (items, (int)total);
    }

    /// <summary>How many bank lines each rule explained in the current version of a day.</summary>
    public IReadOnlyDictionary<MatchRule, int> MatchesByRule(DateOnly day)
    {
        var run = Get(day);
        using var connection = database.Open();
        return connection.Query(
            "SELECT rule, count(*) FROM match_groups WHERE run_id = $r GROUP BY rule",
            r => (Enum.Parse<MatchRule>(r.GetString(0)), r.GetInt32(1)), ("$r", run.Id)).ToDictionary();
    }

    /// <summary>Every match the engine has made and still stands by, by the names used in the source files.</summary>
    public IReadOnlyList<AutomaticMatch> AutomaticMatches()
    {
        using var connection = database.Open();
        return connection.Query(
            """
            SELECT g.id, g.rule, m.side, coalesce(c.entry_id, b.bank_ref)
            FROM match_groups AS g
            JOIN current_runs AS r ON r.id = g.run_id
            JOIN match_items AS m ON m.group_id = g.id
            LEFT JOIN cash_items AS c ON m.side = 'Cashbook' AND c.id = m.item_id
            LEFT JOIN bank_items AS b ON m.side = 'Bank' AND b.id = m.item_id
            """,
            r => (Group: r.GetInt64(0), Rule: r.GetString(1), Side: r.GetString(2), Name: r.GetString(3)))
            .GroupBy(r => (r.Group, r.Rule))
            .Select(g => new AutomaticMatch(
                Enum.Parse<MatchRule>(g.Key.Rule),
                [.. g.Where(r => r.Side == nameof(Side.Cashbook)).Select(r => r.Name)],
                [.. g.Where(r => r.Side == nameof(Side.Bank)).Select(r => r.Name)]))
            .ToList();
    }

    /// <summary>The names of open items, with their ids, for the current version of a day.</summary>
    public IReadOnlyList<(Side Side, long Id, string Name)> OpenItems(DateOnly day)
    {
        var run = Get(day);
        using var connection = database.Open();
        return connection.Query(
            """
            SELECT k.side, k.item_id, coalesce(c.entry_id, b.bank_ref)
            FROM breaks AS k
            LEFT JOIN cash_items AS c ON k.side = 'Cashbook' AND c.id = k.item_id
            LEFT JOIN bank_items AS b ON k.side = 'Bank' AND b.id = k.item_id
            WHERE k.run_id = $r
            """,
            r => (Enum.Parse<Side>(r.GetString(0)), r.GetInt64(1), r.GetString(2)), ("$r", run.Id));
    }

    private static void CheckReady(SqliteConnection connection, DateOnly day)
    {
        var missing = connection.Query(
            """
            SELECT 'the ' || k.column1 || ' file' FROM (VALUES ('cashbook'), ('ledger')) AS k
            WHERE NOT EXISTS (SELECT 1 FROM files AS f WHERE f.kind = k.column1 AND f.day = $d)
            UNION ALL
            SELECT 'the bank statement for ' || a.account
            FROM (
                SELECT account FROM files WHERE kind = 'statement'
                UNION SELECT account FROM cash_items WHERE day <= $d
            ) AS a
            WHERE NOT EXISTS (
                SELECT 1 FROM files AS f WHERE f.kind = 'statement' AND f.day = $d AND f.account = a.account
            )
            """,
            r => r.GetString(0), ("$d", day.Iso()));
        if (missing.Count > 0)
        {
            throw SafeguardingException.Conflict($"{day.Iso()} cannot be reconciled yet. Missing: {string.Join(", ", missing)}.");
        }
        var latest = connection.Scalar<string>("SELECT max(day) FROM runs");
        if (latest is not null && string.CompareOrdinal(day.Iso(), latest) < 0)
        {
            throw SafeguardingException.Conflict($"{latest} has been reconciled, so {day.Iso()} is closed.");
        }
    }

    /// <summary>A fingerprint of everything the answer depends on: files, decisions and settings.</summary>
    private string Digest(SqliteConnection connection, DateOnly day)
    {
        var parts = connection.Query(
            """
            SELECT sha256 FROM files WHERE day <= $d
            UNION ALL
            SELECT 'match ' || match_id FROM manual_match_decisions WHERE approved = 1
            ORDER BY 1
            """,
            r => r.GetString(0), ("$d", day.Iso()));
        parts.Add(options.ToString());
        return Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(string.Join('\n', parts))));
    }

    /// <summary>
    /// Items up to this day that no earlier day has matched and no person has matched by hand. Matches made by an
    /// earlier version of this same day are ignored, which is what lets the day be run again.
    /// </summary>
    private const string StillOpen =
        """
        WHERE i.day <= $d
        AND NOT EXISTS (
            SELECT 1 FROM match_items AS m
            JOIN match_groups AS g ON g.id = m.group_id
            JOIN current_runs AS r ON r.id = g.run_id
            WHERE m.side = $side AND m.item_id = i.id AND r.day < $d
        )
        AND NOT EXISTS (
            SELECT 1 FROM manual_match_items AS m
            JOIN manual_match_decisions AS d ON d.match_id = m.match_id AND d.approved = 1
            WHERE m.side = $side AND m.item_id = i.id
        )
        """;

    private static List<CashItem> OpenCash(SqliteConnection connection, DateOnly day) => connection.Query(
        $"SELECT id, account, day, booked_at, scheme, pence, reference, batch FROM cash_items AS i {StillOpen}",
        r => new CashItem(
            r.GetInt64(0), r.GetString(1), r.Day(2), DateTime.Parse(r.GetString(3), CultureInfo.InvariantCulture),
            Enum.Parse<Scheme>(r.GetString(4)), r.GetInt64(5), r.GetString(6), r.IsDBNull(7) ? null : r.GetString(7)),
        ("$d", day.Iso()), ("$side", nameof(Side.Cashbook)));

    private static List<BankItem> OpenBank(SqliteConnection connection, DateOnly day) => connection.Query(
        $"SELECT id, account, day, scheme, pence, reference, narrative FROM bank_items AS i {StillOpen}",
        r => new BankItem(
            r.GetInt64(0), r.GetString(1), r.Day(2), Enum.Parse<Scheme>(r.GetString(3)), r.GetInt64(4), r.GetString(5),
            r.GetString(6)),
        ("$d", day.Iso()), ("$side", nameof(Side.Bank)));

    private long Save(
        SqliteConnection connection, DateOnly day, string digest, Position p, MatchResult result, string person)
    {
        connection.Execute(
            """
            INSERT INTO runs (
                day, version, input_digest, owed, overdrawn, in_credit, overdrawn_count, cashbook_balance, bank_balance,
                not_banked, not_left, unexplained_in, unexplained_out, run_by, run_at
            )
            SELECT $d, coalesce(max(version), 0) + 1, $h, $owed, $over, $n, $no, $cash, $bank, $nb, $nl, $ui, $uo, $p, $t
            FROM runs WHERE day = $d
            """,
            ("$d", day.Iso()), ("$h", digest), ("$owed", p.Requirement.Owed), ("$over", p.Requirement.Overdrawn),
            ("$n", p.Requirement.CustomersInCredit), ("$no", p.Requirement.CustomersOverdrawn),
            ("$cash", p.CashbookBalance), ("$bank", p.BankBalance), ("$nb", p.ReceiptsNotBanked),
            ("$nl", p.PaymentsNotLeft), ("$ui", p.UnexplainedCredits), ("$uo", p.UnexplainedDebits), ("$p", person),
            ("$t", clock.GetUtcNow().ToString("O")));
        var runId = connection.Scalar<long>("SELECT last_insert_rowid()");
        var groupId = connection.Scalar<long>("SELECT coalesce(max(id), 0) FROM match_groups");
        var numbered = result.Groups.Select((g, i) => (Id: groupId + i + 1, Group: g)).ToList();
        connection.InsertAll(
            "INSERT INTO match_groups (id, run_id, rule, coincidences) VALUES ($i, $r, $k, $c)",
            numbered,
            g => [("$i", g.Id), ("$r", runId), ("$k", g.Group.Rule.ToString()), ("$c", g.Group.ExpectedCoincidences)]);
        connection.InsertAll(
            "INSERT INTO match_items (group_id, side, item_id) VALUES ($g, $s, $i)",
            numbered.SelectMany(g => g.Group.CashIds.Select(i => (g.Id, Side: Side.Cashbook, Item: i))
                .Concat(g.Group.BankIds.Select(i => (g.Id, Side: Side.Bank, Item: i)))),
            m => [("$g", m.Id), ("$s", m.Side.ToString()), ("$i", m.Item)]);
        return runId;
    }

    private void SaveBreaks(SqliteConnection connection, long runId, DateOnly day, MatchResult result)
    {
        var breaks = new BreakClassifier(calendar).Classify(day, result, (account, reference, pence) =>
            connection.Scalar<long>(
                """
                SELECT count(*) FROM bank_items AS i
                JOIN match_items AS m ON m.side = 'Bank' AND m.item_id = i.id
                JOIN match_groups AS g ON g.id = m.group_id
                JOIN current_runs AS r ON r.id = g.run_id
                WHERE i.account = $a AND i.pence = $p AND i.reference = $ref
                """,
                ("$a", account), ("$p", pence), ("$ref", reference)) > 0);
        connection.InsertAll(
            """
            INSERT INTO breaks (run_id, position, side, item_id, account, kind, pence, age_days, reference, note)
            VALUES ($r, $n, $s, $i, $a, $k, $p, $age, $ref, $note)
            """,
            breaks.Select((b, i) => (Break: b, Position: i)),
            x =>
            [
                ("$r", runId), ("$n", x.Position), ("$s", x.Break.Side.ToString()), ("$i", x.Break.ItemId),
                ("$a", x.Break.Account), ("$k", x.Break.Kind.ToString()), ("$p", x.Break.Pence),
                ("$age", x.Break.AgeDays), ("$ref", x.Break.Reference), ("$note", x.Break.Note),
            ]);
    }

    private static RunSummary? Find(SqliteConnection connection, DateOnly day, int? version = null) =>
        connection.Query(
            $"SELECT {RunColumns} FROM runs WHERE day = $d AND ($v IS NULL OR version = $v) ORDER BY version DESC LIMIT 1",
            ReadRun, ("$d", day.Iso()), ("$v", version)).FirstOrDefault();

    private static RunSummary ReadRun(SqliteDataReader r) => new(
        r.GetInt64(0), r.Day(1), r.GetInt32(2), r.GetString(3),
        new Position
        {
            Requirement = new Requirement(r.GetInt64(4), r.GetInt64(5), r.GetInt32(6), r.GetInt32(7)),
            CashbookBalance = r.GetInt64(8),
            BankBalance = r.GetInt64(9),
            ReceiptsNotBanked = r.GetInt64(10),
            PaymentsNotLeft = r.GetInt64(11),
            UnexplainedCredits = r.GetInt64(12),
            UnexplainedDebits = r.GetInt64(13),
        },
        r.GetString(14), r.GetString(15));

    [LoggerMessage(
        Level = LogLevel.Information,
        Message = "Reconciled {Day:yyyy-MM-dd}: {Matches} matches, {Open} open items, surplus {SurplusPence}p")]
    private partial void LogRun(DateOnly day, int matches, int open, long surplusPence);
}
