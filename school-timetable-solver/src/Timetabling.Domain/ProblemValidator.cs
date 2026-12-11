namespace Timetabling.Domain;

/// <summary>A problem that cannot be timetabled as given (bad references, or demand that cannot fit).</summary>
public sealed class ProblemException(string message, IReadOnlyList<string> errors) : Exception(message)
{
    public IReadOnlyList<string> Errors { get; } = errors;
}

/// <summary>
/// Checks a problem before any search runs. Two kinds of check: references (every teacher, room and group exists,
/// teachers are qualified) and counting bounds that prove infeasibility early (a group with 31 lessons in a
/// 30-period week can never be timetabled, however long the solver runs).
/// </summary>
public static class ProblemValidator
{
    public static IReadOnlyList<string> Validate(Problem problem)
    {
        ArgumentNullException.ThrowIfNull(problem);
        var errors = new List<string>();
        var week = problem.Week;
        if (week.Days is < 1 or > 7 || week.PeriodsPerDay is < 1 or > 12)
        {
            errors.Add("week must have 1-7 days of 1-12 periods");
            return errors;
        }

        Duplicates(problem.Teachers.Select(t => t.Id), "teacher", errors);
        Duplicates(problem.Rooms.Select(r => r.Id), "room", errors);
        Duplicates(problem.Groups.Select(g => g.Id), "group", errors);
        Duplicates(problem.Activities.Select(a => a.Id), "activity", errors);

        var teachers = problem.Teachers.GroupBy(t => t.Id, StringComparer.Ordinal).ToDictionary(g => g.Key, g => g.First(), StringComparer.Ordinal);
        var groups = problem.Groups.Select(g => g.Id).ToHashSet(StringComparer.Ordinal);
        var rooms = problem.Rooms.GroupBy(r => r.Id, StringComparer.Ordinal).ToDictionary(g => g.Key, g => g.First(), StringComparer.Ordinal);

        foreach (var teacher in problem.Teachers)
        {
            if (teacher.MaxPerDay < 1)
            {
                errors.Add($"teacher {teacher.Id}: MaxPerDay must be at least 1");
            }

            if (teacher.Unavailable.Any(p => p < 0 || p >= week.Count))
            {
                errors.Add($"teacher {teacher.Id}: unavailable period outside the week");
            }

            if (teacher.HomeRoom is not null && !rooms.ContainsKey(teacher.HomeRoom))
            {
                errors.Add($"teacher {teacher.Id}: unknown home room {teacher.HomeRoom}");
            }
        }

        foreach (var room in problem.Rooms.Where(r => r.Capacity < 1))
        {
            errors.Add($"room {room.Id}: capacity must be positive");
        }

        foreach (var activity in problem.Activities)
        {
            ValidateActivity(activity, week, teachers, groups, problem.Rooms, errors);
        }

        if (errors.Count == 0)
        {
            CountingBounds(problem, errors);
        }

        return errors;
    }

    public static void ThrowIfInvalid(Problem problem)
    {
        var errors = Validate(problem);
        if (errors.Count > 0)
        {
            throw new ProblemException($"The problem has {errors.Count} error(s).", errors);
        }
    }

    private static void ValidateActivity(
        Activity activity,
        Week week,
        Dictionary<string, Teacher> teachers,
        HashSet<string> groups,
        IReadOnlyList<Room> rooms,
        List<string> errors)
    {
        var where = $"activity {activity.Id}";
        if (activity.Length is < 1 or > 3)
        {
            errors.Add($"{where}: length must be 1-3 periods");
        }

        if (activity.Sessions.Count == 0)
        {
            errors.Add($"{where}: needs at least one session");
        }

        if (activity.Groups.Count == 0)
        {
            errors.Add($"{where}: needs at least one group");
        }

        foreach (var group in activity.Groups.Where(g => !groups.Contains(g)))
        {
            errors.Add($"{where}: unknown group {group}");
        }

        if (activity.Groups.Distinct(StringComparer.Ordinal).Count() != activity.Groups.Count)
        {
            errors.Add($"{where}: a group is listed twice");
        }

        if (activity.Sessions.Select(s => s.TeacherId).Distinct(StringComparer.Ordinal).Count() != activity.Sessions.Count)
        {
            errors.Add($"{where}: a teacher cannot teach two sessions of the same activity");
        }

        foreach (var session in activity.Sessions)
        {
            if (!teachers.TryGetValue(session.TeacherId, out var teacher))
            {
                errors.Add($"{where}: unknown teacher {session.TeacherId}");
                continue;
            }

            if (teacher.CoverSupervisor)
            {
                errors.Add($"{where}: {teacher.Id} is a cover supervisor and cannot be timetabled");
            }

            var subject = session.Subject ?? activity.Subject;
            if (!teacher.Subjects.Contains(subject, StringComparer.Ordinal))
            {
                errors.Add($"{where}: {teacher.Id} is not qualified to teach {subject}");
            }

            if (!rooms.Any(r => r.Kind == session.RoomKind && r.Capacity >= session.Size))
            {
                errors.Add($"{where}: no {session.RoomKind} room holds {session.Size} students");
            }
        }

        if (activity.PinnedStart is { } pin && !week.CanStart(pin, activity.Length))
        {
            errors.Add($"{where}: pinned start {pin} is not a legal start for a {activity.Length}-period lesson");
        }
    }

    /// <summary>Necessary conditions only: passing them does not prove a timetable exists.</summary>
    private static void CountingBounds(Problem problem, List<string> errors)
    {
        var week = problem.Week;
        var groupLoad = new Dictionary<string, int>(StringComparer.Ordinal);
        var teacherLoad = new Dictionary<string, int>(StringComparer.Ordinal);
        var kindLoad = new Dictionary<RoomKind, int>();
        var kindConcurrent = new Dictionary<RoomKind, int>();
        foreach (var activity in problem.Activities)
        {
            foreach (var group in activity.Groups)
            {
                groupLoad[group] = groupLoad.GetValueOrDefault(group) + activity.Length;
            }

            foreach (var session in activity.Sessions)
            {
                teacherLoad[session.TeacherId] = teacherLoad.GetValueOrDefault(session.TeacherId) + activity.Length;
                kindLoad[session.RoomKind] = kindLoad.GetValueOrDefault(session.RoomKind) + activity.Length;
            }

            foreach (var kind in activity.Sessions.GroupBy(s => s.RoomKind))
            {
                kindConcurrent[kind.Key] = Math.Max(kindConcurrent.GetValueOrDefault(kind.Key), kind.Count());
            }
        }

        foreach (var (group, load) in groupLoad.Where(kv => kv.Value > week.Count))
        {
            errors.Add($"group {group}: {load} periods of lessons do not fit in a {week.Count}-period week");
        }

        foreach (var teacher in problem.Teachers)
        {
            var load = teacherLoad.GetValueOrDefault(teacher.Id);
            // MaxPerDay is a soft limit (penalised, not forbidden), so only presence in school is a hard bound.
            var inSchool = week.Count - teacher.Unavailable.Distinct().Count();
            if (load > inSchool)
            {
                errors.Add($"teacher {teacher.Id}: teaches {load} periods but is only in school for {inSchool}");
            }
        }

        foreach (var (kind, load) in kindLoad)
        {
            var roomsOfKind = problem.Rooms.Count(r => r.Kind == kind);
            if (load > roomsOfKind * week.Count)
            {
                errors.Add($"{kind} rooms: {load} room-periods needed but only {roomsOfKind * week.Count} exist");
            }

            if (kindConcurrent.GetValueOrDefault(kind) > roomsOfKind)
            {
                errors.Add($"{kind} rooms: one activity needs {kindConcurrent[kind]} at once but there are {roomsOfKind}");
            }
        }
    }

    private static void Duplicates(IEnumerable<string> ids, string what, List<string> errors)
    {
        foreach (var id in ids.GroupBy(i => i, StringComparer.Ordinal).Where(g => g.Count() > 1).Select(g => g.Key))
        {
            errors.Add($"duplicate {what} id {id}");
        }
    }
}
