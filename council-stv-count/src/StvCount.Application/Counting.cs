using System.Collections.Immutable;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging;
using StvCount.Application.Persistence;
using StvCount.Domain;

namespace StvCount.Application;

public sealed record CountRun(int RunNumber, string Fingerprint, CountRecord Record);

public sealed record Rejections(RejectionGround Ground, int Papers);

public sealed record Declaration(Contest Contest, CountRun Run, ImmutableArray<Rejections> Rejected);

/// <summary>Runs counts, records lots and declares. The papers are read fresh from the database every time.</summary>
public sealed partial class Counting(Database database, TimeProvider clock, ILogger<Counting> logger)
{
    private static readonly JsonSerializerOptions Json = new() { Converters = { new JsonStringEnumConverter() } };

    public CountRun Count(string actor, long contestId) => database.Write(connection =>
    {
        var contest = ContestService.LoadOpen(connection, contestId);
        RequireReady(ContestService.LoadProgress(connection, contest));
        var profile = LoadProfile(connection, contest);
        var fingerprint = profile.Fingerprint();
        var record = StatutoryCounter.Count(profile, contest.Seats, LoadLots(connection, contestId, fingerprint));
        var number = (int)connection.Scalar<long>(
            "SELECT coalesce(max(run_no), 0) + 1 FROM count_run WHERE contest_id = $id", ("$id", contestId));
        connection.Run(
            """
            INSERT INTO count_run (contest_id, run_no, fingerprint, record, complete, run_at)
            VALUES ($id, $n, $f, $r, $c, $at)
            """,
            ("$id", contestId), ("$n", number), ("$f", fingerprint), ("$r", JsonSerializer.Serialize(record, Json)),
            ("$c", record.IsComplete ? 1 : 0), ("$at", ContestService.Stamp(clock)));
        AuditLog.Append(
            connection, clock, contestId, actor, "count.run",
            $"run {number}: {record.ValidPapers} papers, quota {record.Quota}, {record.Stages.Length} stages, "
            + (record.IsComplete ? "complete" : "waiting for a lot") + $", papers sha256 {fingerprint[..16]}");
        LogRun(contestId, number, record.Stages.Length, record.IsComplete);
        return new CountRun(number, fingerprint, record);
    });

    /// <summary>
    /// Records the result of a lot that was drawn in the hall. It must answer the question the last
    /// run stopped at. It is tied to the fingerprint of the papers: if a paper changes, the draw is void.
    /// </summary>
    public CountRun RecordLot(string actor, long contestId, int chosen)
    {
        database.Write(connection =>
        {
            ContestService.LoadOpen(connection, contestId);
            var run = LastRun(connection, contestId);
            var pending = run?.Record.Pending
                ?? throw new CountingException(ErrorKind.Conflict, "The last count is not waiting for a lot.");
            if (!pending.Tied.Contains(chosen))
            {
                throw new CountingException(ErrorKind.Invalid, $"Candidate {chosen} is not in the tie.");
            }

            connection.Run(
                """
                INSERT INTO lot (contest_id, fingerprint, stage, purpose, tied, chosen, drawn_by)
                VALUES ($id, $f, $s, $p, $t, $c, $by) ON CONFLICT DO NOTHING
                """,
                ("$id", contestId), ("$f", run.Fingerprint), ("$s", pending.Stage), ("$p", pending.Purpose.ToString()),
                ("$t", RankingText.Write(pending.Tied)), ("$c", chosen), ("$by", actor));
            AuditLog.Append(
                connection, clock, contestId, actor, "lot.drawn",
                $"stage {pending.Stage}, {pending.Purpose} between {RankingText.Write(pending.Tied)}: {chosen}");
            return chosen;
        });
        return Count(actor, contestId);
    }

    /// <summary>Declares the last run, after counting the papers again and checking the record independently.</summary>
    public Declaration Declare(string actor, long contestId)
    {
        database.Write(connection =>
        {
            var contest = ContestService.LoadOpen(connection, contestId);
            RequireReady(ContestService.LoadProgress(connection, contest));
            var run = LastRun(connection, contestId);
            if (run is null || !run.Record.IsComplete)
            {
                throw new CountingException(ErrorKind.Conflict, "There is no complete count to declare.");
            }

            var profile = LoadProfile(connection, contest);
            if (profile.Fingerprint() != run.Fingerprint)
            {
                throw new CountingException(ErrorKind.Conflict, "The papers have changed since the last count. Count again.");
            }

            var problems = CountVerifier.Check(profile, run.Record);
            if (!problems.IsEmpty)
            {
                LogVerificationFailed(contestId, problems[0]);
                throw new CountingException(ErrorKind.Conflict, $"The count failed its independent check: {problems[0]}");
            }

            AuditLog.Append(
                connection, clock, contestId, actor, "result.declared",
                $"run {run.RunNumber}: elected {RankingText.Write(run.Record.Elected)}");
            return connection.Run("UPDATE contest SET status = 'Declared' WHERE id = $id", ("$id", contestId));
        });
        return Result(contestId);
    }

    /// <summary>The published result. Before the declaration there is nothing to see, not even that a count exists.</summary>
    public Declaration Result(long contestId) => database.Read(connection =>
    {
        var contest = ContestService.Load(connection, contestId);
        if (!contest.Declared)
        {
            throw new CountingException(ErrorKind.NotFound, $"{contest.Ward} has not been declared yet.");
        }

        var rejected = connection.Query(
            "SELECT ground, count(*) FROM paper WHERE contest_id = $id AND status = 'Rejected' GROUP BY ground ORDER BY ground",
            r => new Rejections(Enum.Parse<RejectionGround>(r.GetString(0)), r.GetInt32(1)), ("$id", contestId));
        return new Declaration(contest, LastRun(connection, contestId)!, [.. rejected]);
    });

    /// <summary>The papers behind a declared result, so that anybody can count them again.</summary>
    public string PublishedPapers(long contestId) => database.Read(connection =>
    {
        var contest = ContestService.Load(connection, contestId);
        return contest.Declared
            ? BltFile.Write(new(contest.Ward, contest.Seats, contest.Candidates, LoadProfile(connection, contest)))
            : throw new CountingException(ErrorKind.NotFound, $"{contest.Ward} has not been declared yet.");
    });

    private static void RequireReady(Progress progress)
    {
        if (progress.Received != progress.Verified)
        {
            throw new CountingException(
                ErrorKind.Conflict, $"{progress.Received} of {progress.Verified} verified papers have been scanned.");
        }

        var waiting = progress.AwaitingAdjudicators + progress.AwaitingReturningOfficer;
        if (waiting > 0)
        {
            throw new CountingException(ErrorKind.Conflict, $"{waiting} doubtful papers still need a decision.");
        }

        if (progress.Valid == 0)
        {
            throw new CountingException(ErrorKind.Conflict, "There are no valid papers.");
        }
    }

    private static BallotProfile LoadProfile(SqliteConnection connection, Contest contest) => BallotProfile.Create(
        contest.Candidates.Length,
        connection.Query(
            "SELECT ranking, count(*) FROM paper WHERE contest_id = $id AND status = 'Valid' GROUP BY ranking",
            r => new RankedPapers(RankingText.Read(r.GetString(0)), r.GetInt32(1)), ("$id", contest.Id)));

    private static List<DrawnLot> LoadLots(SqliteConnection connection, long contestId, string fingerprint) => connection.Query(
        "SELECT stage, purpose, tied, chosen FROM lot WHERE contest_id = $id AND fingerprint = $f ORDER BY stage",
        r => new DrawnLot(r.GetInt32(0), Enum.Parse<LotPurpose>(r.GetString(1)), RankingText.Read(r.GetString(2)), r.GetInt32(3)),
        ("$id", contestId), ("$f", fingerprint));

    private static CountRun? LastRun(SqliteConnection connection, long contestId) => connection.Query(
        "SELECT run_no, fingerprint, record FROM count_run WHERE contest_id = $id ORDER BY run_no DESC LIMIT 1",
        r => new CountRun(r.GetInt32(0), r.GetString(1), JsonSerializer.Deserialize<CountRecord>(r.GetString(2), Json)!),
        ("$id", contestId)).SingleOrDefault();

    [LoggerMessage(Level = LogLevel.Information, Message = "Contest {ContestId} run {Run}: {Stages} stages, complete={Complete}")]
    private partial void LogRun(long contestId, int run, int stages, bool complete);

    [LoggerMessage(Level = LogLevel.Error, Message = "Contest {ContestId} failed verification: {Problem}")]
    private partial void LogVerificationFailed(long contestId, string problem);
}
