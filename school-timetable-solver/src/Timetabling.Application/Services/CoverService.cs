using Timetabling.Application.Persistence;
using Timetabling.Domain;

namespace Timetabling.Application.Services;

/// <summary>
/// Daily cover against the published timetable. Fairness uses the cover each teacher has done since the start of
/// the school year (1 September), read from the database, so it carries across days and restarts.
/// </summary>
public sealed class CoverService(TimetableStore store, SchoolService schools, TimeProvider clock)
{
    public async Task<(int Version, CoverPlan Plan)> PlanAsync(string schoolId, DateOnly date, IReadOnlyCollection<string> absent, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(absent);
        var (_, problem) = await schools.GetAsync(schoolId, ct);
        var errors = new List<string>();
        var day = date.DayOfWeek switch
        {
            DayOfWeek.Monday => 0,
            DayOfWeek.Tuesday => 1,
            DayOfWeek.Wednesday => 2,
            DayOfWeek.Thursday => 3,
            DayOfWeek.Friday => 4,
            _ => -1,
        };
        if (day < 0 || day >= problem.Week.Days)
        {
            errors.Add($"{date:yyyy-MM-dd} is not a school day");
        }

        if (absent.Count == 0)
        {
            errors.Add("name at least one absent teacher");
        }

        errors.AddRange(absent.Where(id => problem.Teachers.All(t => t.Id != id)).Select(id => $"unknown teacher {id}"));
        if (errors.Count > 0)
        {
            throw new ValidationException("Invalid cover request.", errors);
        }

        var version = await store.PublishedVersionAsync(schoolId, ct)
            ?? throw new ConflictException("Publish a timetable before planning cover.");
        var (_, timetable) = (await store.GetTimetableAsync(schoolId, version, ct))!.Value;
        var yearStart = new DateOnly(date.Month >= 9 ? date.Year : date.Year - 1, 9, 1);
        var history = await store.CoverCountsAsync(schoolId, yearStart, date, ct);
        var plan = CoverPlanner.Plan(problem, timetable, absent, day, history);
        await store.ReplaceCoverAsync(schoolId, date, version, plan, clock.GetUtcNow(), ct);
        return (version, plan);
    }

    public async Task<IReadOnlyList<CoverAssignment>> GetAsync(string schoolId, DateOnly date, CancellationToken ct)
    {
        await schools.GetAsync(schoolId, ct);
        return await store.GetCoverAsync(schoolId, date, ct);
    }
}
