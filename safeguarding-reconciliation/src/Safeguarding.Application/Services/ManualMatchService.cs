using Microsoft.Data.Sqlite;
using Safeguarding.Application.Persistence;
using Safeguarding.Domain.Matching;

namespace Safeguarding.Application.Services;

public sealed record ManualMatch(
    long Id, string Reason, string ProposedBy, string Status, string? DecidedBy, IReadOnlyList<long> CashIds,
    IReadOnlyList<long> BankIds);

/// <summary>
/// Matches the engine refused to make. One person proposes, another approves, and the amounts still have to agree:
/// a person can supply missing evidence but cannot sign a difference away.
/// </summary>
public sealed class ManualMatchService(Database database, TimeProvider clock)
{
    public ManualMatch Propose(
        IReadOnlyCollection<long> cashIds, IReadOnlyCollection<long> bankIds, string reason, string person)
    {
        if (cashIds.Count == 0 || bankIds.Count == 0)
        {
            throw SafeguardingException.Invalid("A match needs at least one item from each side.");
        }
        if (string.IsNullOrWhiteSpace(reason) || reason.Length > 500)
        {
            throw SafeguardingException.Invalid("Give a reason of up to 500 characters.");
        }
        return database.Write(connection =>
        {
            var cash = Load(connection, Side.Cashbook, cashIds);
            var bank = Load(connection, Side.Bank, bankIds);
            if (cash.Concat(bank).Select(i => i.Account).Distinct(StringComparer.Ordinal).Count() > 1)
            {
                throw SafeguardingException.Invalid("Every item in a match must belong to the same account.");
            }
            if (cash.Sum(i => i.Pence) != bank.Sum(i => i.Pence))
            {
                throw SafeguardingException.Invalid("The two sides do not add up to the same amount.");
            }
            connection.Execute(
                "INSERT INTO manual_matches (reason, proposed_by, proposed_at) VALUES ($r, $p, $t)",
                ("$r", reason.Trim()), ("$p", person), ("$t", clock.GetUtcNow().ToString("O")));
            var id = connection.Scalar<long>("SELECT last_insert_rowid()");
            connection.InsertAll(
                "INSERT INTO manual_match_items (match_id, side, item_id) VALUES ($m, $s, $i)",
                cashIds.Distinct().Select(i => (Side.Cashbook, i)).Concat(bankIds.Distinct().Select(i => (Side.Bank, i))),
                x => [("$m", id), ("$s", x.Item1.ToString()), ("$i", x.i)]);
            return Read(connection, id)!;
        });
    }

    public ManualMatch Decide(long id, bool approve, string person) => database.Write(connection =>
    {
        var match = Read(connection, id) ?? throw SafeguardingException.NotFound($"There is no match {id}.");
        if (match.Status != "Proposed")
        {
            throw SafeguardingException.Conflict($"Match {id} has already been decided.");
        }
        if (approve && string.Equals(match.ProposedBy, person, StringComparison.Ordinal))
        {
            throw SafeguardingException.Conflict("A second person has to approve a match you proposed.");
        }
        if (approve)
        {
            // Time has passed since the proposal, so the items may have been matched in the meantime.
            Load(connection, Side.Cashbook, match.CashIds);
            Load(connection, Side.Bank, match.BankIds);
        }
        connection.Execute(
            "INSERT INTO manual_match_decisions (match_id, approved, decided_by, decided_at) VALUES ($m, $a, $p, $t)",
            ("$m", id), ("$a", approve ? 1 : 0), ("$p", person), ("$t", clock.GetUtcNow().ToString("O")));
        return Read(connection, id)!;
    });

    private static List<(string Account, long Pence)> Load(
        SqliteConnection connection, Side side, IReadOnlyCollection<long> ids)
    {
        var table = side == Side.Cashbook ? "cash_items" : "bank_items";
        var items = new List<(string, long)>();
        foreach (var id in ids.Distinct())
        {
            var found = connection.Query(
                $"SELECT account, pence FROM {table} WHERE id = $i", r => (r.GetString(0), r.GetInt64(1)), ("$i", id));
            if (found is not [var item])
            {
                throw SafeguardingException.NotFound($"There is no {side} item {id}.");
            }
            var taken = connection.Scalar<long>(
                """
                SELECT (
                    SELECT count(*) FROM match_items AS m
                    JOIN match_groups AS g ON g.id = m.group_id
                    JOIN current_runs AS r ON r.id = g.run_id
                    WHERE m.side = $s AND m.item_id = $i
                ) + (
                    SELECT count(*) FROM manual_match_items AS m
                    JOIN manual_match_decisions AS d ON d.match_id = m.match_id AND d.approved = 1
                    WHERE m.side = $s AND m.item_id = $i
                )
                """,
                ("$s", side.ToString()), ("$i", id));
            if (taken > 0)
            {
                throw SafeguardingException.Conflict($"{side} item {id} is already matched.");
            }
            items.Add(item);
        }
        return items;
    }

    private static ManualMatch? Read(SqliteConnection connection, long id)
    {
        var items = connection.Query(
            "SELECT side, item_id FROM manual_match_items WHERE match_id = $m ORDER BY item_id",
            r => (Side: r.GetString(0), Id: r.GetInt64(1)), ("$m", id)).ToLookup(i => i.Side, i => i.Id);
        return connection.Query(
            """
            SELECT m.reason, m.proposed_by, d.approved, d.decided_by FROM manual_matches AS m
            LEFT JOIN manual_match_decisions AS d ON d.match_id = m.id
            WHERE m.id = $m
            """,
            r => new ManualMatch(
                id, r.GetString(0), r.GetString(1),
                r.IsDBNull(2) ? "Proposed" : r.GetInt64(2) == 1 ? "Approved" : "Rejected",
                r.IsDBNull(3) ? null : r.GetString(3), [.. items["Cashbook"]], [.. items["Bank"]]),
            ("$m", id)).FirstOrDefault();
    }
}
