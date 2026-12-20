using System.Collections.Immutable;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using StvCount.Application.Persistence;
using StvCount.Domain;

namespace StvCount.Application;

/// <param name="BatchNumber"></param>
/// <param name="DeclaredPapers">The number written on the batch header by the person who bundled it.</param>
/// <param name="Papers"></param>
public sealed record ScannedBatch(int BatchNumber, int DeclaredPapers, ImmutableArray<ScannedPaper> Papers);

public sealed record BatchReceipt(int BatchNumber, int Papers, int Valid, int Doubtful, int Truncated, bool AlreadyReceived);

/// <summary>Takes scanned batches in. A batch goes in whole or not at all.</summary>
public sealed class BatchIntake(Database database, TimeProvider clock)
{
    public BatchReceipt Receive(string actor, long contestId, ScannedBatch batch)
    {
        ArgumentNullException.ThrowIfNull(batch);
        if (batch.Papers.Length != batch.DeclaredPapers || batch.Papers.IsEmpty)
        {
            throw new CountingException(
                ErrorKind.Invalid,
                $"Batch {batch.BatchNumber} declares {batch.DeclaredPapers} papers and the scanner read {batch.Papers.Length}. Scan it again.");
        }

        var hash = ContentHash(batch);
        return database.Write(connection =>
        {
            var contest = ContestService.LoadOpen(connection, contestId);
            var known = connection.Scalar<string>(
                "SELECT content_hash FROM batch WHERE contest_id = $id AND batch_no = $b", ("$id", contestId), ("$b", batch.BatchNumber));
            var readings = Read(batch, contest.Candidates.Length);
            var valid = readings.Count(r => r.Reading is Reading.Clear);
            var receipt = new BatchReceipt(
                batch.BatchNumber, batch.Papers.Length, valid, batch.Papers.Length - valid,
                readings.Count(r => r.Reading is Reading.Clear { Truncated: true }), known is not null);
            if (known is not null)
            {
                return known == hash
                    ? receipt
                    : throw new CountingException(ErrorKind.Conflict, $"Batch {batch.BatchNumber} was already received with different papers.");
            }

            RefuseRepeatedPapers(connection, contestId, batch);
            var received = ContestService.LoadProgress(connection, contest).Received;
            if (received + batch.Papers.Length > contest.VerifiedPapers)
            {
                throw new CountingException(
                    ErrorKind.Conflict,
                    $"Batch {batch.BatchNumber} would bring the total to {received + batch.Papers.Length}, above the {contest.VerifiedPapers} papers verified.");
            }

            connection.Run(
                "INSERT INTO batch (contest_id, batch_no, papers, content_hash, received_at) VALUES ($id, $b, $n, $h, $at)",
                ("$id", contestId), ("$b", batch.BatchNumber), ("$n", batch.Papers.Length), ("$h", hash), ("$at", ContestService.Stamp(clock)));
            Insert(connection, contestId, batch.BatchNumber, readings);
            AuditLog.Append(
                connection, clock, contestId, actor, "batch.received",
                $"batch {batch.BatchNumber}: {receipt.Papers} papers, {receipt.Doubtful} doubtful, sha256 {hash[..16]}");
            return receipt;
        });
    }

    private static List<(ScannedPaper Paper, Reading Reading)> Read(ScannedBatch batch, int candidates)
    {
        try
        {
            return [.. batch.Papers.Select(p => (p, MarkReader.Read(p, candidates)))];
        }
        catch (ArgumentException e)
        {
            throw new CountingException(ErrorKind.Invalid, e.Message);
        }
    }

    private static void RefuseRepeatedPapers(Microsoft.Data.Sqlite.SqliteConnection connection, long contestId, ScannedBatch batch)
    {
        var numbers = JsonSerializer.Serialize(batch.Papers.Select(p => p.PaperNumber));
        var repeated = batch.Papers.GroupBy(p => p.PaperNumber).Where(g => g.Count() > 1).Select(g => g.Key)
            .Concat(connection.Query(
                "SELECT paper_no FROM paper WHERE contest_id = $id AND paper_no IN (SELECT value FROM json_each($n))",
                r => r.GetString(0), ("$id", contestId), ("$n", numbers)))
            .Distinct().Order(StringComparer.Ordinal).ToArray();
        if (repeated.Length > 0)
        {
            throw new CountingException(
                ErrorKind.Conflict, $"{repeated.Length} papers have been scanned before, starting with {string.Join(", ", repeated.Take(5))}.");
        }
    }

    private static void Insert(
        Microsoft.Data.Sqlite.SqliteConnection connection, long contestId, int batchNumber, List<(ScannedPaper Paper, Reading Reading)> readings)
    {
        using var insert = connection.Command(
            """
            INSERT INTO paper (contest_id, paper_no, batch_no, marks, status, ranking, ground, reason, truncated)
            VALUES ($id, $no, $batch, $marks, $status, $ranking, $ground, $reason, $truncated)
            """,
            ("$id", contestId), ("$no", null), ("$batch", batchNumber), ("$marks", null), ("$status", null),
            ("$ranking", null), ("$ground", null), ("$reason", null), ("$truncated", 0));
        foreach (var (paper, reading) in readings)
        {
            insert.Parameters["$no"].Value = paper.PaperNumber;
            insert.Parameters["$marks"].Value = JsonSerializer.Serialize(paper.Marks);
            var (status, ranking, ground, reason, truncated) = reading switch
            {
                Reading.Clear c => ("Valid", RankingText.Write(c.Ranking), (string?)null, (string?)null, c.Truncated),
                Reading.Doubtful d => ("Doubtful", null, d.ProposedGround.ToString(), d.Reason, false),
                _ => throw new InvalidOperationException("Unknown reading."),
            };
            insert.Parameters["$status"].Value = status;
            insert.Parameters["$ranking"].Value = (object?)ranking ?? DBNull.Value;
            insert.Parameters["$ground"].Value = (object?)ground ?? DBNull.Value;
            insert.Parameters["$reason"].Value = (object?)reason ?? DBNull.Value;
            insert.Parameters["$truncated"].Value = truncated ? 1 : 0;
            insert.ExecuteNonQuery();
        }
    }

    private static string ContentHash(ScannedBatch batch) =>
        Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(JsonSerializer.Serialize(batch.Papers))));
}

/// <summary>Rankings are stored as comma-separated candidate positions, most preferred first.</summary>
internal static class RankingText
{
    public static string Write(IEnumerable<int> ranking) => string.Join(',', ranking);

    public static ImmutableArray<int> Read(string text) =>
        [.. text.Split(',').Select(t => int.Parse(t, System.Globalization.CultureInfo.InvariantCulture))];
}
