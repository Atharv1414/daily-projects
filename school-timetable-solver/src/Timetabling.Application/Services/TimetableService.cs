using Timetabling.Application.Persistence;
using Timetabling.Domain;

namespace Timetabling.Application.Services;

public sealed record PublishResult(int Version, int? Archived);

/// <summary>Reads, publishes and compares timetable versions.</summary>
public sealed class TimetableService(TimetableStore store, SchoolService schools, TimeProvider clock)
{
    public async Task<(TimetableVersion Version, Timetable Timetable)> GetAsync(string schoolId, int version, CancellationToken ct)
    {
        await schools.GetAsync(schoolId, ct);
        return await store.GetTimetableAsync(schoolId, version, ct)
            ?? throw new NotFoundException($"Timetable version {version} not found for {schoolId}.");
    }

    public async Task<IReadOnlyList<TimetableVersion>> ListAsync(string schoolId, CancellationToken ct)
    {
        await schools.GetAsync(schoolId, ct);
        return await store.ListTimetablesAsync(schoolId, ct);
    }

    /// <summary>
    /// Publishes a draft. Refused when the draft was solved against older data (the fingerprint differs), when
    /// anything is unplaced, or when the independent checker finds a clash; the old published version is archived
    /// in the same transaction.
    /// </summary>
    public async Task<PublishResult> PublishAsync(string schoolId, int version, CancellationToken ct)
    {
        var (summary, problem) = await schools.GetAsync(schoolId, ct);
        var (meta, timetable) = await GetAsync(schoolId, version, ct);
        if (meta.Status != "draft")
        {
            throw new ConflictException($"Version {version} is {meta.Status}; only drafts can be published.");
        }

        if (meta.Fingerprint != summary.Fingerprint)
        {
            throw new ConflictException($"Version {version} was solved against older data (revision changed). Re-solve before publishing.");
        }

        var check = TimetableChecker.Check(problem, timetable.Placements);
        if (check.UnplacedCount > 0 || !check.IsValid)
        {
            var errors = check.Violations.Take(20).ToList();
            if (check.UnplacedCount > 0)
            {
                errors.Insert(0, $"{check.UnplacedCount} activities are not placed");
            }

            throw new ValidationException($"Version {version} cannot be published.", errors);
        }

        var previous = await store.PublishedVersionAsync(schoolId, ct);
        if (!await store.PublishAsync(schoolId, version, clock.GetUtcNow(), ct))
        {
            throw new ConflictException($"Version {version} changed while publishing; reload and try again.");
        }

        return new PublishResult(version, previous == version ? null : previous);
    }

    public async Task<IReadOnlyList<TimetableCell>> ForGroupAsync(string schoolId, int version, string groupId, CancellationToken ct)
    {
        var (_, problem) = await schools.GetAsync(schoolId, ct);
        var (_, timetable) = await GetAsync(schoolId, version, ct);
        return problem.Groups.Any(g => g.Id == groupId)
            ? TimetableViews.ForGroup(problem, timetable, groupId)
            : throw new NotFoundException($"Group {groupId} not found.");
    }

    public async Task<IReadOnlyList<TimetableCell>> ForTeacherAsync(string schoolId, int version, string teacherId, CancellationToken ct)
    {
        var (_, problem) = await schools.GetAsync(schoolId, ct);
        var (_, timetable) = await GetAsync(schoolId, version, ct);
        return problem.Teachers.Any(t => t.Id == teacherId)
            ? TimetableViews.ForTeacher(problem, timetable, teacherId)
            : throw new NotFoundException($"Teacher {teacherId} not found.");
    }

    public async Task<IReadOnlyList<(string ActivityId, int From, int To)>> DiffAsync(string schoolId, int from, int to, CancellationToken ct)
    {
        var (_, before) = await GetAsync(schoolId, from, ct);
        var (_, after) = await GetAsync(schoolId, to, ct);
        return TimetableViews.Diff(before, after);
    }

    public async Task<CheckResult> CheckAsync(string schoolId, int version, CancellationToken ct)
    {
        var (_, problem) = await schools.GetAsync(schoolId, ct);
        var (_, timetable) = await GetAsync(schoolId, version, ct);
        return TimetableChecker.Check(problem, timetable.Placements);
    }
}
