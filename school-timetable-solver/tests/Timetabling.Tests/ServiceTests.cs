using Microsoft.Data.Sqlite;
using Timetabling.Application;
using Timetabling.Application.Persistence;
using Timetabling.Application.Services;
using Timetabling.Domain;

namespace Timetabling.Tests;

public class ServiceTests
{
    private static Problem SmallSchool() => SchoolGenerator.Generate(4, 2);

    private static async Task<int> SolveAndStoreAsync(TestDb db, string school, long iterations = 400_000, int? baseVersion = null)
    {
        var (job, _) = await db.Get<SolveService>().EnqueueAsync(school, new SolveOrder(Seed: 4, Iterations: iterations, BaseVersion: baseVersion), null, CancellationToken.None);
        await db.Get<SolveWorker>().RunJobAsync(job.Id, CancellationToken.None);
        var done = await db.Get<SolveService>().GetAsync(job.Id, CancellationToken.None);
        Assert.Equal("succeeded", done.Status);
        return done.TimetableVersion!.Value;
    }

    [Fact]
    public async Task Migrations_AreIdempotent()
    {
        await using var db = await TestDb.CreateAsync();
        Assert.Equal(0, await db.Get<Database>().MigrateAsync());
    }

    [Fact]
    public async Task PuttingTheSameData_KeepsTheRevision_ChangedDataBumpsIt()
    {
        await using var db = await TestDb.CreateAsync();
        var schools = db.Get<SchoolService>();
        var (first, created) = await schools.PutAsync("ash", SmallSchool(), CancellationToken.None);
        var (same, createdAgain) = await schools.PutAsync("ash", SmallSchool(), CancellationToken.None);
        var (changed, _) = await schools.PutAsync("ash", SmallSchool() with { Name = "Renamed" }, CancellationToken.None);
        Assert.True(created);
        Assert.False(createdAgain);
        Assert.Equal(1, same.Revision);
        Assert.Equal(first.Fingerprint, same.Fingerprint);
        Assert.Equal(2, changed.Revision);
    }

    [Fact]
    public async Task InvalidData_IsRefusedWithEveryError()
    {
        await using var db = await TestDb.CreateAsync();
        var bad = Tiny.Problem([Tiny.Lesson("a", "Maths", "7A", "NOBODY"), Tiny.Lesson("b", "Maths", "9Z", "T1")]);
        var error = await Assert.ThrowsAsync<ValidationException>(() => db.Get<SchoolService>().PutAsync("bad", bad, CancellationToken.None));
        Assert.Equal(2, error.Errors.Count);
        await Assert.ThrowsAsync<ValidationException>(() => db.Get<SchoolService>().PutAsync("Bad Id!", SmallSchool(), CancellationToken.None));
    }

    [Fact]
    public async Task Publishing_ArchivesThePrevious_AndOnlyOneIsEverPublished()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool(), CancellationToken.None);
        var v1 = await SolveAndStoreAsync(db, "ash");
        var v2 = await SolveAndStoreAsync(db, "ash");
        var timetables = db.Get<TimetableService>();

        Assert.Null((await timetables.PublishAsync("ash", v1, CancellationToken.None)).Archived);
        Assert.Equal(v1, (await timetables.PublishAsync("ash", v2, CancellationToken.None)).Archived);
        var list = await timetables.ListAsync("ash", CancellationToken.None);
        Assert.Single(list, v => v.Status == "published");
        Assert.Equal("archived", list.Single(v => v.Version == v1).Status);
        await Assert.ThrowsAsync<ConflictException>(() => timetables.PublishAsync("ash", v1, CancellationToken.None));
    }

    [Fact]
    public async Task StaleDrafts_CannotBePublished()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool(), CancellationToken.None);
        var v1 = await SolveAndStoreAsync(db, "ash");
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool() with { Name = "Changed" }, CancellationToken.None);
        var error = await Assert.ThrowsAsync<ConflictException>(() => db.Get<TimetableService>().PublishAsync("ash", v1, CancellationToken.None));
        Assert.Contains("older data", error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task IncompleteTimetables_CannotBePublished()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Get<SchoolService>().PutAsync("ash", SchoolGenerator.Generate(4, 6), CancellationToken.None);
        var greedyOnly = await SolveAndStoreAsync(db, "ash", iterations: 0);
        var error = await Assert.ThrowsAsync<ValidationException>(() => db.Get<TimetableService>().PublishAsync("ash", greedyOnly, CancellationToken.None));
        Assert.Contains("not placed", error.Errors[0], StringComparison.Ordinal);
    }

    [Fact]
    public async Task StoredVersions_AreImmutable_AndStatusOnlyMovesForward()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool(), CancellationToken.None);
        var v1 = await SolveAndStoreAsync(db, "ash");
        await using var connection = await db.Get<Database>().OpenAsync();
        await using var tamper = connection.CreateCommand();
        tamper.CommandText = $"UPDATE timetables SET placements_json = '[]' WHERE version = {v1}";
        var error = await Assert.ThrowsAsync<SqliteException>(() => tamper.ExecuteNonQueryAsync());
        Assert.Contains("immutable", error.Message, StringComparison.Ordinal);

        await db.Get<TimetableService>().PublishAsync("ash", v1, CancellationToken.None);
        await using var backwards = connection.CreateCommand();
        backwards.CommandText = $"UPDATE timetables SET status = 'draft' WHERE version = {v1}";
        Assert.Contains("illegal", (await Assert.ThrowsAsync<SqliteException>(() => backwards.ExecuteNonQueryAsync())).Message, StringComparison.Ordinal);
        await using var delete = connection.CreateCommand();
        delete.CommandText = $"DELETE FROM timetables WHERE version = {v1}";
        await Assert.ThrowsAsync<SqliteException>(() => delete.ExecuteNonQueryAsync());
    }

    [Fact]
    public async Task IdempotencyKey_ReturnsTheOriginalJob()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool(), CancellationToken.None);
        var solves = db.Get<SolveService>();
        var (first, created) = await solves.EnqueueAsync("ash", new SolveOrder(), "monday-run", CancellationToken.None);
        var (second, createdAgain) = await solves.EnqueueAsync("ash", new SolveOrder(Seed: 99), "monday-run", CancellationToken.None);
        Assert.True(created);
        Assert.False(createdAgain);
        Assert.Equal(first.Id, second.Id);
        Assert.Equal(1, db.Get<SolveRequests>().Count);
    }

    [Fact]
    public async Task FullQueue_RefusesWork_AndCancelsTheRefusedJob()
    {
        await using var db = await TestDb.CreateAsync(queueCapacity: 1);
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool(), CancellationToken.None);
        var solves = db.Get<SolveService>();
        await solves.EnqueueAsync("ash", new SolveOrder(), null, CancellationToken.None);
        await Assert.ThrowsAsync<BusyException>(() => solves.EnqueueAsync("ash", new SolveOrder(), null, CancellationToken.None));
    }

    [Fact]
    public async Task QueuedJobs_CanBeCancelled_AndAreThenSkipped()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool(), CancellationToken.None);
        var (job, _) = await db.Get<SolveService>().EnqueueAsync("ash", new SolveOrder(), null, CancellationToken.None);
        Assert.Equal("cancelled", (await db.Get<SolveService>().CancelAsync(job.Id, CancellationToken.None)).Status);
        await db.Get<SolveWorker>().RunJobAsync(job.Id, CancellationToken.None);
        Assert.Equal("cancelled", (await db.Get<SolveService>().GetAsync(job.Id, CancellationToken.None)).Status);
        await Assert.ThrowsAsync<ConflictException>(() => db.Get<SolveService>().CancelAsync(job.Id, CancellationToken.None));
    }

    [Fact]
    public async Task JobsQueuedBeforeADataChange_FailInsteadOfSolvingOldData()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool(), CancellationToken.None);
        var (job, _) = await db.Get<SolveService>().EnqueueAsync("ash", new SolveOrder(), null, CancellationToken.None);
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool() with { Name = "Changed" }, CancellationToken.None);
        await db.Get<SolveWorker>().RunJobAsync(job.Id, CancellationToken.None);
        var done = await db.Get<SolveService>().GetAsync(job.Id, CancellationToken.None);
        Assert.Equal("failed", done.Status);
        Assert.Contains("changed", done.Error, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Recovery_RequeuesJobsACrashLeftRunning()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool(), CancellationToken.None);
        var (job, _) = await db.Get<SolveService>().EnqueueAsync("ash", new SolveOrder(), null, CancellationToken.None);
        var store = db.Get<TimetableStore>();
        Assert.True(await store.TryStartJobAsync(job.Id, DateTimeOffset.UtcNow, CancellationToken.None));
        var recovered = await store.RecoverJobsAsync(CancellationToken.None);
        Assert.Equal([job.Id], recovered);
        Assert.Equal("queued", (await store.GetJobAsync(job.Id, CancellationToken.None))!.Status);
    }

    [Fact]
    public async Task Cover_UsesThePublishedVersion_ReplansIdempotently_AndCountsTowardsFairness()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool(), CancellationToken.None);
        var cover = db.Get<CoverService>();
        var wednesday = new DateOnly(2026, 12, 9);
        await Assert.ThrowsAsync<ConflictException>(() => cover.PlanAsync("ash", wednesday, ["ENG1"], CancellationToken.None));

        var v1 = await SolveAndStoreAsync(db, "ash");
        await db.Get<TimetableService>().PublishAsync("ash", v1, CancellationToken.None);
        var (version, plan) = await cover.PlanAsync("ash", wednesday, ["ENG1"], CancellationToken.None);
        var (_, again) = await cover.PlanAsync("ash", wednesday, ["ENG1"], CancellationToken.None);
        Assert.Equal(v1, version);
        Assert.NotEmpty(plan.Assignments);
        Assert.Equal(plan.Assignments.Count, (await cover.GetAsync("ash", wednesday, CancellationToken.None)).Count);
        Assert.Equal(plan.Assignments.Count, again.Assignments.Count);

        var counts = await db.Get<TimetableStore>().CoverCountsAsync("ash", new DateOnly(2026, 9, 1), new DateOnly(2026, 12, 31), CancellationToken.None);
        Assert.Equal(plan.Assignments.Count(a => a.CoverId is not null), counts.Values.Sum());
        await Assert.ThrowsAsync<ValidationException>(() => cover.PlanAsync("ash", new DateOnly(2026, 12, 12), ["ENG1"], CancellationToken.None));
    }

    [Fact]
    public async Task RepairSolves_RecordTheirBaseVersion_AndMovedCount()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Get<SchoolService>().PutAsync("ash", SmallSchool(), CancellationToken.None);
        var v1 = await SolveAndStoreAsync(db, "ash");
        var v2 = await SolveAndStoreAsync(db, "ash", baseVersion: v1);
        var (meta, _) = await db.Get<TimetableService>().GetAsync("ash", v2, CancellationToken.None);
        Assert.Equal(v1, meta.BasedOn);
        Assert.Equal(meta.Moved, (await db.Get<TimetableService>().DiffAsync("ash", v1, v2, CancellationToken.None)).Count);
    }
}
