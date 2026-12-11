using System.Globalization;
using Microsoft.Data.Sqlite;
using Timetabling.Domain;

namespace Timetabling.Application.Persistence;

public sealed record SchoolSummary(
    string Id,
    string Name,
    string Fingerprint,
    int Revision,
    int Groups,
    int Teachers,
    int Rooms,
    int Activities,
    DateTimeOffset UpdatedAt);

public sealed record SolveJob(
    string Id,
    string SchoolId,
    string Status,
    int Seed,
    long Iterations,
    int? BaseVersion,
    string Fingerprint,
    long ProgressIterations,
    int? BestCost,
    int? TimetableVersion,
    string? Error,
    DateTimeOffset CreatedAt,
    DateTimeOffset? StartedAt,
    DateTimeOffset? FinishedAt);

public sealed record TimetableVersion(
    string SchoolId,
    int Version,
    string Status,
    string Fingerprint,
    int? BasedOn,
    int TotalCost,
    int Unplaced,
    int Moved,
    CostBreakdown Cost,
    DateTimeOffset CreatedAt,
    DateTimeOffset? PublishedAt);

/// <summary>All SQL lives here. Every write that depends on current state is a conditional UPDATE or runs in an
/// immediate transaction, so two API calls racing cannot both win.</summary>
public sealed class TimetableStore(Database database)
{
    public async Task<(SchoolSummary School, bool Created)> UpsertSchoolAsync(string id, Problem problem, string fingerprint, DateTimeOffset now, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        var existed = await ScalarAsync(connection, tx, "SELECT COUNT(*) FROM schools WHERE id = $id", ct, ("$id", id)) > 0;
        await ExecAsync(connection, tx, """
            INSERT INTO schools (id, name, problem_json, fingerprint, revision, created_at, updated_at)
            VALUES ($id, $name, $json, $fp, 1, $now, $now)
            ON CONFLICT (id) DO UPDATE SET
                name = excluded.name, problem_json = excluded.problem_json, fingerprint = excluded.fingerprint,
                revision = revision + 1, updated_at = excluded.updated_at
            WHERE schools.fingerprint <> excluded.fingerprint
            """, ct, ("$id", id), ("$name", problem.Name), ("$json", Json.Serialize(problem)), ("$fp", fingerprint), ("$now", Iso(now)));
        await tx.CommitAsync(ct);
        var school = await GetSchoolAsync(id, ct) ?? throw new InvalidOperationException("school vanished");
        return (school.Summary, !existed);
    }

    public async Task<(SchoolSummary Summary, Problem Problem)?> GetSchoolAsync(string id, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = Command(connection, null, "SELECT id, name, fingerprint, revision, updated_at, problem_json FROM schools WHERE id = $id", ("$id", id));
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        if (!await reader.ReadAsync(ct))
        {
            return null;
        }

        var problem = Json.Deserialize<Problem>(reader.GetString(5));
        var summary = new SchoolSummary(
            reader.GetString(0),
            reader.GetString(1),
            reader.GetString(2),
            reader.GetInt32(3),
            problem.Groups.Count,
            problem.Teachers.Count,
            problem.Rooms.Count,
            problem.Activities.Count,
            Parse(reader.GetString(4)));
        return (summary, problem);
    }

    /// <summary>Inserts a queued job, or returns the existing one when the idempotency key was used before.</summary>
    public async Task<(SolveJob Job, bool Created)> InsertJobAsync(SolveJob job, string? idempotencyKey, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        var inserted = await ExecAsync(connection, null, """
            INSERT INTO solve_jobs (id, school_id, idempotency_key, status, seed, iterations, base_version, fingerprint, created_at)
            VALUES ($id, $school, $key, 'queued', $seed, $iterations, $base, $fp, $now)
            ON CONFLICT (school_id, idempotency_key) DO NOTHING
            """, ct, ("$id", job.Id), ("$school", job.SchoolId), ("$key", idempotencyKey), ("$seed", job.Seed), ("$iterations", job.Iterations),
            ("$base", job.BaseVersion), ("$fp", job.Fingerprint), ("$now", Iso(job.CreatedAt)));
        if (inserted == 1)
        {
            return (job, true);
        }

        var existingId = await TextAsync(connection, "SELECT id FROM solve_jobs WHERE school_id = $school AND idempotency_key = $key", ct, ("$school", job.SchoolId), ("$key", idempotencyKey));
        return ((await GetJobAsync(existingId!, ct))!, false);
    }

    public async Task<SolveJob?> GetJobAsync(string id, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = Command(connection, null, """
            SELECT id, school_id, status, seed, iterations, base_version, fingerprint, progress_iterations, best_cost,
                   timetable_version, error, created_at, started_at, finished_at
            FROM solve_jobs WHERE id = $id
            """, ("$id", id));
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        if (!await reader.ReadAsync(ct))
        {
            return null;
        }

        return new SolveJob(
            reader.GetString(0),
            reader.GetString(1),
            reader.GetString(2),
            reader.GetInt32(3),
            reader.GetInt64(4),
            reader.IsDBNull(5) ? null : reader.GetInt32(5),
            reader.GetString(6),
            reader.GetInt64(7),
            reader.IsDBNull(8) ? null : reader.GetInt32(8),
            reader.IsDBNull(9) ? null : reader.GetInt32(9),
            reader.IsDBNull(10) ? null : reader.GetString(10),
            Parse(reader.GetString(11)),
            reader.IsDBNull(12) ? null : Parse(reader.GetString(12)),
            reader.IsDBNull(13) ? null : Parse(reader.GetString(13)));
    }

    /// <summary>queued → running. False if the job was cancelled (or taken) first.</summary>
    public async Task<bool> TryStartJobAsync(string id, DateTimeOffset now, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        return await ExecAsync(connection, null, "UPDATE solve_jobs SET status = 'running', started_at = $now WHERE id = $id AND status = 'queued'", ct, ("$id", id), ("$now", Iso(now))) == 1;
    }

    public async Task UpdateProgressAsync(string id, long iterations, int bestCost, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await ExecAsync(connection, null, "UPDATE solve_jobs SET progress_iterations = $it, best_cost = $cost WHERE id = $id AND status = 'running'", ct, ("$id", id), ("$it", iterations), ("$cost", bestCost));
    }

    public async Task FinishJobAsync(string id, string status, int? version, int? bestCost, string? error, DateTimeOffset now, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await ExecAsync(connection, null, """
            UPDATE solve_jobs SET status = $status, timetable_version = $version, best_cost = COALESCE($cost, best_cost), error = $error, finished_at = $now
            WHERE id = $id AND status = 'running'
            """, ct, ("$id", id), ("$status", status), ("$version", version), ("$cost", bestCost), ("$error", error), ("$now", Iso(now)));
    }

    public async Task<bool> CancelQueuedJobAsync(string id, DateTimeOffset now, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        return await ExecAsync(connection, null, "UPDATE solve_jobs SET status = 'cancelled', finished_at = $now WHERE id = $id AND status = 'queued'", ct, ("$id", id), ("$now", Iso(now))) == 1;
    }

    /// <summary>After a crash: jobs left running go back to queued, and every queued job is returned for re-enqueueing.</summary>
    public async Task<IReadOnlyList<string>> RecoverJobsAsync(CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await ExecAsync(connection, null, "UPDATE solve_jobs SET status = 'queued', started_at = NULL, progress_iterations = 0 WHERE status = 'running'", ct);
        await using var cmd = Command(connection, null, "SELECT id FROM solve_jobs WHERE status = 'queued' ORDER BY created_at, id");
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        var ids = new List<string>();
        while (await reader.ReadAsync(ct))
        {
            ids.Add(reader.GetString(0));
        }

        return ids;
    }

    /// <summary>Stores a new immutable version; the version number is allocated inside the same immediate transaction.</summary>
    public async Task<int> SaveTimetableAsync(string schoolId, string fingerprint, int? basedOn, string? jobId, Timetable timetable, int unplaced, int moved, DateTimeOffset now, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        var version = (int)await ScalarAsync(connection, tx, "SELECT COALESCE(MAX(version), 0) + 1 FROM timetables WHERE school_id = $school", ct, ("$school", schoolId));
        await ExecAsync(connection, tx, """
            INSERT INTO timetables (school_id, version, fingerprint, based_on, status, placements_json, cost_json, total_cost, unplaced, moved, job_id, created_at)
            VALUES ($school, $version, $fp, $based, 'draft', $placements, $cost, $total, $unplaced, $moved, $job, $now)
            """, ct, ("$school", schoolId), ("$version", version), ("$fp", fingerprint), ("$based", basedOn), ("$placements", Json.Serialize(timetable.Placements)),
            ("$cost", Json.Serialize(timetable.Cost)), ("$total", timetable.Cost.Total), ("$unplaced", unplaced), ("$moved", moved), ("$job", jobId), ("$now", Iso(now)));
        await tx.CommitAsync(ct);
        return version;
    }

    public async Task<(TimetableVersion Version, Timetable Timetable)?> GetTimetableAsync(string schoolId, int version, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = Command(connection, null, $"{SelectVersion} WHERE school_id = $school AND version = $version", ("$school", schoolId), ("$version", version));
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        if (!await reader.ReadAsync(ct))
        {
            return null;
        }

        var meta = ReadVersion(reader);
        var placements = Json.Deserialize<List<Placement>>(reader.GetString(11));
        return (meta, new Timetable(placements, meta.Cost));
    }

    public async Task<IReadOnlyList<TimetableVersion>> ListTimetablesAsync(string schoolId, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = Command(connection, null, $"{SelectVersion} WHERE school_id = $school ORDER BY version DESC", ("$school", schoolId));
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        var list = new List<TimetableVersion>();
        while (await reader.ReadAsync(ct))
        {
            list.Add(ReadVersion(reader));
        }

        return list;
    }

    public async Task<int?> PublishedVersionAsync(string schoolId, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        var text = await TextAsync(connection, "SELECT version FROM timetables WHERE school_id = $school AND status = 'published'", ct, ("$school", schoolId));
        return text is null ? null : int.Parse(text, CultureInfo.InvariantCulture);
    }

    /// <summary>Archives the current published version and publishes <paramref name="version"/> atomically.</summary>
    public async Task<bool> PublishAsync(string schoolId, int version, DateTimeOffset now, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        await ExecAsync(connection, tx, "UPDATE timetables SET status = 'archived' WHERE school_id = $school AND status = 'published' AND version <> $version", ct, ("$school", schoolId), ("$version", version));
        var changed = await ExecAsync(connection, tx, "UPDATE timetables SET status = 'published', published_at = $now WHERE school_id = $school AND version = $version AND status = 'draft'", ct,
            ("$school", schoolId), ("$version", version), ("$now", Iso(now)));
        if (changed != 1)
        {
            await tx.RollbackAsync(ct);
            return false;
        }

        await tx.CommitAsync(ct);
        return true;
    }

    public async Task<Dictionary<string, int>> CoverCountsAsync(string schoolId, DateOnly since, DateOnly before, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = Command(connection, null, """
            SELECT cover_teacher, COUNT(*) FROM cover_assignments
            WHERE school_id = $school AND cover_teacher IS NOT NULL AND cover_date >= $since AND cover_date < $before
            GROUP BY cover_teacher
            """, ("$school", schoolId), ("$since", Iso(since)), ("$before", Iso(before)));
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        var counts = new Dictionary<string, int>(StringComparer.Ordinal);
        while (await reader.ReadAsync(ct))
        {
            counts[reader.GetString(0)] = reader.GetInt32(1);
        }

        return counts;
    }

    /// <summary>Replaces the cover plan for one date in a single transaction, so re-planning is idempotent.</summary>
    public async Task ReplaceCoverAsync(string schoolId, DateOnly date, int version, CoverPlan plan, DateTimeOffset now, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        await ExecAsync(connection, tx, "DELETE FROM cover_assignments WHERE school_id = $school AND cover_date = $date", ct, ("$school", schoolId), ("$date", Iso(date)));
        foreach (var a in plan.Assignments)
        {
            await ExecAsync(connection, tx, """
                INSERT INTO cover_assignments (school_id, cover_date, timetable_version, activity_id, absent_teacher, subject, start_period, length, cover_teacher, kind, cost, created_at)
                VALUES ($school, $date, $version, $activity, $absent, $subject, $start, $length, $cover, $kind, $cost, $now)
                """, ct, ("$school", schoolId), ("$date", Iso(date)), ("$version", version), ("$activity", a.ActivityId), ("$absent", a.AbsentTeacherId), ("$subject", a.Subject),
                ("$start", a.Start), ("$length", a.Length), ("$cover", a.CoverId), ("$kind", a.Kind.ToString()), ("$cost", a.Cost), ("$now", Iso(now)));
        }

        await tx.CommitAsync(ct);
    }

    public async Task<IReadOnlyList<CoverAssignment>> GetCoverAsync(string schoolId, DateOnly date, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = Command(connection, null, """
            SELECT activity_id, absent_teacher, subject, start_period, length, cover_teacher, kind, cost FROM cover_assignments
            WHERE school_id = $school AND cover_date = $date ORDER BY start_period, activity_id
            """, ("$school", schoolId), ("$date", Iso(date)));
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        var list = new List<CoverAssignment>();
        while (await reader.ReadAsync(ct))
        {
            list.Add(new CoverAssignment(
                reader.GetString(0),
                reader.GetString(1),
                reader.GetString(2),
                reader.GetInt32(3),
                reader.GetInt32(4),
                reader.IsDBNull(5) ? null : reader.GetString(5),
                Enum.Parse<CoverKind>(reader.GetString(6)),
                reader.GetInt32(7)));
        }

        return list;
    }

    // ---- helpers -------------------------------------------------------------------------------------------

    private const string SelectVersion = """
        SELECT school_id, version, status, fingerprint, based_on, total_cost, unplaced, moved, cost_json, created_at, published_at, placements_json
        FROM timetables
        """;

    private static TimetableVersion ReadVersion(SqliteDataReader reader) => new(
        reader.GetString(0),
        reader.GetInt32(1),
        reader.GetString(2),
        reader.GetString(3),
        reader.IsDBNull(4) ? null : reader.GetInt32(4),
        reader.GetInt32(5),
        reader.GetInt32(6),
        reader.GetInt32(7),
        Json.Deserialize<CostBreakdown>(reader.GetString(8)),
        Parse(reader.GetString(9)),
        reader.IsDBNull(10) ? null : Parse(reader.GetString(10)));

    private static SqliteCommand Command(SqliteConnection connection, SqliteTransaction? tx, string sql, params (string Name, object? Value)[] parameters)
    {
        var cmd = connection.CreateCommand();
        cmd.Transaction = tx;
        cmd.CommandText = sql;
        foreach (var (name, value) in parameters)
        {
            cmd.Parameters.AddWithValue(name, value ?? DBNull.Value);
        }

        return cmd;
    }

    private static async Task<int> ExecAsync(SqliteConnection connection, SqliteTransaction? tx, string sql, CancellationToken ct, params (string Name, object? Value)[] parameters)
    {
        await using var cmd = Command(connection, tx, sql, parameters);
        return await cmd.ExecuteNonQueryAsync(ct);
    }

    private static async Task<long> ScalarAsync(SqliteConnection connection, SqliteTransaction? tx, string sql, CancellationToken ct, params (string Name, object? Value)[] parameters)
    {
        await using var cmd = Command(connection, tx, sql, parameters);
        return Convert.ToInt64(await cmd.ExecuteScalarAsync(ct), CultureInfo.InvariantCulture);
    }

    private static async Task<string?> TextAsync(SqliteConnection connection, string sql, CancellationToken ct, params (string Name, object? Value)[] parameters)
    {
        await using var cmd = Command(connection, null, sql, parameters);
        var value = await cmd.ExecuteScalarAsync(ct);
        return value is null or DBNull ? null : Convert.ToString(value, CultureInfo.InvariantCulture);
    }

    private static string Iso(DateTimeOffset value) => value.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture);

    private static string Iso(DateOnly value) => value.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);

    private static DateTimeOffset Parse(string value) => DateTimeOffset.Parse(value, CultureInfo.InvariantCulture, DateTimeStyles.RoundtripKind);
}
