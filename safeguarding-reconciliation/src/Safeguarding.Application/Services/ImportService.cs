using System.Globalization;
using System.Security.Cryptography;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging;
using Safeguarding.Application.Files;
using Safeguarding.Application.Persistence;

namespace Safeguarding.Application.Services;

/// <param name="AlreadyHeld">True when this exact file was imported before, so nothing was added.</param>
public sealed record ImportReceipt(string Kind, DateOnly Day, int Lines, string Sha256, bool AlreadyHeld);

/// <summary>
/// Takes in the three daily files. Sending the same file twice is harmless; sending a different file under the same
/// name is refused, and so is a statement that does not carry on from the one before it.
/// </summary>
public sealed partial class ImportService(Database database, TimeProvider clock, ILogger<ImportService> logger)
{
    public ImportReceipt Statement(byte[] content, string person)
    {
        var statement = Camt053Reader.Read(new MemoryStream(content));
        return Import("statement", statement.Account, statement.Day, statement.Id, content, person, statement.Lines.Count,
            statement.Closing, (connection, fileId) =>
            {
                var previous = connection.Query(
                    "SELECT day, closing FROM files WHERE kind = 'statement' AND account = $a AND id <> $f ORDER BY day DESC LIMIT 1",
                    r => (Day: r.Day(0), Closing: r.GetInt64(1)), ("$a", statement.Account), ("$f", fileId));
                if (previous is [var last])
                {
                    if (statement.Day <= last.Day)
                    {
                        throw SafeguardingException.Conflict(
                            $"Account {statement.Account} already has a statement for {last.Day.Iso()}.");
                    }
                    if (statement.Opening != last.Closing)
                    {
                        throw SafeguardingException.Conflict(string.Create(
                            CultureInfo.InvariantCulture,
                            $"A statement is missing: {statement.Id} opens at {statement.Opening / 100m:0.00} but the last one closed at {last.Closing / 100m:0.00}."));
                    }
                }
                else if (statement.Opening != 0)
                {
                    throw SafeguardingException.Conflict("The first statement for an account must open at zero.");
                }

                connection.InsertAll(
                    """
                    INSERT INTO bank_items (file_id, bank_ref, account, day, scheme, pence, reference, narrative)
                    VALUES ($f, $ref, $a, $d, $s, $p, $r, $n)
                    """,
                    statement.Lines,
                    l =>
                    [
                        ("$f", fileId), ("$ref", l.BankRef), ("$a", statement.Account), ("$d", l.Day.Iso()),
                        ("$s", l.Scheme.ToString()), ("$p", l.Pence), ("$r", l.Reference), ("$n", l.Narrative),
                    ]);
            });
    }

    public ImportReceipt Cashbook(DateOnly day, string name, byte[] content, string person)
    {
        var lines = CsvFiles.ReadCashbook(new MemoryStream(content));
        if (lines.FirstOrDefault(l => DateOnly.FromDateTime(l.BookedAt) != day) is { } stray)
        {
            throw SafeguardingException.Invalid($"Entry {stray.EntryId} was not booked on {day.Iso()}.");
        }
        return Import("cashbook", "", day, name, content, person, lines.Count, null, (connection, fileId) =>
            connection.InsertAll(
                """
                INSERT INTO cash_items (file_id, entry_id, account, day, booked_at, scheme, pence, reference, batch)
                VALUES ($f, $e, $a, $d, $t, $s, $p, $r, $b)
                """,
                lines,
                l =>
                [
                    ("$f", fileId), ("$e", l.EntryId), ("$a", l.Account), ("$d", day.Iso()),
                    ("$t", l.BookedAt.ToString("s", CultureInfo.InvariantCulture)), ("$s", l.Scheme.ToString()),
                    ("$p", l.Pence), ("$r", l.Reference), ("$b", l.Batch),
                ]));
    }

    public ImportReceipt Ledger(DateOnly day, string name, byte[] content, string person)
    {
        var lines = CsvFiles.ReadLedger(new MemoryStream(content));
        return Import("ledger", "", day, name, content, person, lines.Count, null, (connection, fileId) =>
            connection.InsertAll(
                "INSERT INTO customer_entries (file_id, entry_id, customer, day, pence) VALUES ($f, $e, $c, $d, $p)",
                lines,
                l => [("$f", fileId), ("$e", l.EntryId), ("$c", l.Customer), ("$d", day.Iso()), ("$p", l.Pence)]));
    }

    private ImportReceipt Import(
        string kind,
        string account,
        DateOnly day,
        string sourceId,
        byte[] content,
        string person,
        int lines,
        long? closing,
        Action<SqliteConnection, long> store)
    {
        var sha = Convert.ToHexStringLower(SHA256.HashData(content));
        try
        {
            return database.Write(connection =>
            {
                if (connection.Scalar<long>("SELECT count(*) FROM files WHERE sha256 = $h", ("$h", sha)) > 0)
                {
                    return new ImportReceipt(kind, day, lines, sha, AlreadyHeld: true);
                }
                var latest = connection.Scalar<string>("SELECT max(day) FROM runs");
                if (latest is not null && string.CompareOrdinal(day.Iso(), latest) < 0)
                {
                    throw SafeguardingException.Conflict(
                        $"{latest} has been reconciled, so {day.Iso()} is closed. Book the correction on an open day.");
                }

                connection.Execute(
                    """
                    INSERT INTO files (kind, account, day, source_id, sha256, lines, closing, imported_by, imported_at)
                    VALUES ($k, $a, $d, $s, $h, $l, $c, $p, $t)
                    """,
                    ("$k", kind), ("$a", account), ("$d", day.Iso()), ("$s", sourceId), ("$h", sha), ("$l", lines),
                    ("$c", closing), ("$p", person), ("$t", clock.GetUtcNow().ToString("O")));
                store(connection, connection.Scalar<long>("SELECT last_insert_rowid()"));
                LogImported(kind, sourceId, day, lines);
                return new ImportReceipt(kind, day, lines, sha, AlreadyHeld: false);
            });
        }
        catch (SqliteException e) when (e.SqliteErrorCode == 19)
        {
            throw SafeguardingException.Conflict(
                $"Nothing was imported from '{sourceId}': it reuses a file name or an entry id that is already held.");
        }
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Imported {Kind} {Source} for {Day:yyyy-MM-dd}: {Lines} lines")]
    private partial void LogImported(string kind, string source, DateOnly day, int lines);
}
