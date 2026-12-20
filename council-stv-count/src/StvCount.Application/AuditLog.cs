using System.Security.Cryptography;
using System.Text;
using Microsoft.Data.Sqlite;
using StvCount.Application.Persistence;

namespace StvCount.Application;

public sealed record AuditEntry(long Seq, string At, string Actor, string Action, string Detail, string PrevHash, string Hash);

/// <summary>A hash-chained log written in the same transaction as the change it describes.</summary>
public sealed class AuditLog(Database database)
{
    private static readonly string Genesis = new('0', 64);

    public IReadOnlyList<AuditEntry> Entries(long contestId) => database.Read(c => Load(c, contestId));

    /// <summary>Returns the first entry that does not follow from the one before, or null if the chain holds.</summary>
    public long? FirstBrokenEntry(long contestId)
    {
        var previous = Genesis;
        var expected = 1L;
        foreach (var entry in Entries(contestId))
        {
            if (entry.Seq != expected || entry.PrevHash != previous || entry.Hash != HashOf(contestId, entry))
            {
                return entry.Seq;
            }

            previous = entry.Hash;
            expected++;
        }

        return null;
    }

    internal static void Append(SqliteConnection connection, TimeProvider clock, long contestId, string actor, string action, string detail)
    {
        var last = connection.Query(
            "SELECT seq, hash FROM audit WHERE contest_id = $id ORDER BY seq DESC LIMIT 1",
            r => (Seq: r.GetInt64(0), Hash: r.GetString(1)), ("$id", contestId));
        var (seq, previous) = last.Count == 0 ? (0L, Genesis) : last[0];
        var entry = new AuditEntry(seq + 1, ContestService.Stamp(clock), actor, action, detail, previous, string.Empty);
        connection.Run(
            """
            INSERT INTO audit (contest_id, seq, at, actor, action, detail, prev_hash, hash)
            VALUES ($id, $seq, $at, $actor, $action, $detail, $prev, $hash)
            """,
            ("$id", contestId), ("$seq", entry.Seq), ("$at", entry.At), ("$actor", actor), ("$action", action),
            ("$detail", detail), ("$prev", previous), ("$hash", HashOf(contestId, entry)));
    }

    private static List<AuditEntry> Load(SqliteConnection connection, long contestId) => connection.Query(
        "SELECT seq, at, actor, action, detail, prev_hash, hash FROM audit WHERE contest_id = $id ORDER BY seq",
        r => new AuditEntry(r.GetInt64(0), r.GetString(1), r.GetString(2), r.GetString(3), r.GetString(4), r.GetString(5), r.GetString(6)),
        ("$id", contestId));

    /// <summary>Lengths are part of the text, so moving a character between fields changes the hash.</summary>
    private static string HashOf(long contestId, AuditEntry e)
    {
        string[] parts = [$"{contestId}", $"{e.Seq}", e.At, e.Actor, e.Action, e.Detail, e.PrevHash];
        var text = string.Concat(parts.Select(p => $"{p.Length}:{p}|"));
        return Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(text)));
    }
}
