namespace Timetabling.Domain;

public sealed record CheckResult(IReadOnlyList<string> Violations, CostBreakdown Cost, int UnplacedCount, int MovedCount)
{
    public bool IsValid => Violations.Count == 0;
}

/// <summary>
/// Scores and checks a timetable from its public form (string ids), written separately from the solver's
/// incremental bookkeeping. Tests compare the two, and the API refuses to publish anything this rejects, so a
/// bug in the fast path cannot reach a school.
/// </summary>
public static class TimetableChecker
{
    public static CheckResult Check(Problem problem, IReadOnlyList<Placement> placements, IReadOnlyList<Placement>? reference = null)
    {
        ArgumentNullException.ThrowIfNull(problem);
        ArgumentNullException.ThrowIfNull(placements);
        var week = problem.Week;
        var w = problem.Weights;
        var violations = new List<string>();
        var activities = problem.Activities.ToDictionary(a => a.Id, StringComparer.Ordinal);
        var teachers = problem.Teachers.ToDictionary(t => t.Id, StringComparer.Ordinal);
        var rooms = problem.Rooms.ToDictionary(r => r.Id, StringComparer.Ordinal);
        var given = new Dictionary<string, Placement>(StringComparer.Ordinal);
        foreach (var placement in placements)
        {
            if (!activities.ContainsKey(placement.ActivityId))
            {
                violations.Add($"unknown activity {placement.ActivityId}");
            }
            else if (!given.TryAdd(placement.ActivityId, placement))
            {
                violations.Add($"activity {placement.ActivityId} is placed twice");
            }
        }

        var teacherUse = new Dictionary<(string, int), string>();
        var groupUse = new Dictionary<(string, int), string>();
        var roomUse = new Dictionary<(string, int), string>();
        var teacherLessons = new Dictionary<(string Teacher, int Day), SortedDictionary<int, string>>();
        var groupStarts = new Dictionary<(string Group, int Day), List<(int Start, Activity Activity)>>();
        int unplaced = 0, unplacedCost = 0;
        foreach (var activity in problem.Activities)
        {
            if (!given.TryGetValue(activity.Id, out var placement) || !placement.IsPlaced)
            {
                unplaced++;
                unplacedCost += w.Unplaced * activity.Length * activity.Sessions.Count;
                continue;
            }

            var s = placement.Start;
            if (!week.CanStart(s, activity.Length))
            {
                violations.Add($"{activity.Id}: illegal start {s} for a {activity.Length}-period lesson");
                continue;
            }

            if (activity.PinnedStart is { } pin && pin != s)
            {
                violations.Add($"{activity.Id}: pinned to {week.Label(pin)} but placed at {week.Label(s)}");
            }

            if (placement.Rooms.Count != activity.Sessions.Count)
            {
                violations.Add($"{activity.Id}: {placement.Rooms.Count} rooms for {activity.Sessions.Count} sessions");
                continue;
            }

            for (var k = 0; k < activity.Sessions.Count; k++)
            {
                var session = activity.Sessions[k];
                if (!rooms.TryGetValue(placement.Rooms[k], out var room))
                {
                    violations.Add($"{activity.Id}: unknown room {placement.Rooms[k]}");
                    continue;
                }

                if (room.Kind != session.RoomKind)
                {
                    violations.Add($"{activity.Id}: {room.Id} is {room.Kind}, needs {session.RoomKind}");
                }

                if (room.Capacity < session.Size)
                {
                    violations.Add($"{activity.Id}: {room.Id} holds {room.Capacity}, class has {session.Size}");
                }
            }

            for (var p = s; p < s + activity.Length; p++)
            {
                for (var k = 0; k < activity.Sessions.Count; k++)
                {
                    var teacher = activity.Sessions[k].TeacherId;
                    if (teachers[teacher].Unavailable.Contains(p))
                    {
                        violations.Add($"{activity.Id}: {teacher} is not in school at {week.Label(p)}");
                    }

                    Claim(teacherUse, (teacher, p), activity.Id, $"teacher {teacher}", week, violations);
                    Claim(roomUse, (placement.Rooms[k], p), activity.Id, $"room {placement.Rooms[k]}", week, violations);
                    var key = (teacher, week.Day(p));
                    if (!teacherLessons.TryGetValue(key, out var day))
                    {
                        teacherLessons[key] = day = [];
                    }

                    day[week.PeriodOfDay(p)] = placement.Rooms[k];
                }

                foreach (var group in activity.Groups)
                {
                    Claim(groupUse, (group, p), activity.Id, $"group {group}", week, violations);
                }
            }

            foreach (var group in activity.Groups)
            {
                var key = (group, week.Day(s));
                if (!groupStarts.TryGetValue(key, out var list))
                {
                    groupStarts[key] = list = [];
                }

                list.Add((s, activity));
            }
        }

        int gaps = 0, over = 0, changes = 0;
        foreach (var ((teacher, _), lessons) in teacherLessons)
        {
            var periods = lessons.Keys.ToList();
            gaps += periods[^1] - periods[0] + 1 - periods.Count;
            over += Math.Max(0, periods.Count - teachers[teacher].MaxPerDay);
            for (var k = 1; k < periods.Count; k++)
            {
                if (periods[k] == periods[k - 1] + 1 && lessons[periods[k]] != lessons[periods[k - 1]])
                {
                    changes++;
                }
            }
        }

        int repeats = 0, afternoon = 0;
        foreach (var list in groupStarts.Values)
        {
            repeats += list.Count - list.Select(x => x.Activity.Subject).Distinct(StringComparer.Ordinal).Count();
            afternoon += list.Count(x => x.Activity.MorningPreferred && week.IsAfternoon(x.Start));
        }

        var moved = 0;
        if (reference is not null)
        {
            foreach (var old in reference.Where(r => r.IsPlaced))
            {
                if (given.TryGetValue(old.ActivityId, out var now) && now.IsPlaced && now.Start != old.Start)
                {
                    moved++;
                }
            }
        }

        var cost = new CostBreakdown(
            unplacedCost,
            repeats * w.SameSubjectSameDay,
            gaps * w.TeacherGap,
            over * w.OverDailyMax,
            afternoon * w.CoreInAfternoon,
            changes * w.RoomChange,
            moved * w.Moved,
            0);
        cost = cost with
        {
            Total = cost.Unplaced + cost.SameSubjectSameDay + cost.TeacherGaps + cost.OverDailyMax + cost.CoreInAfternoon + cost.RoomChanges + cost.Moved,
        };
        return new CheckResult(violations, cost, unplaced, moved);
    }

    private static void Claim(Dictionary<(string, int), string> use, (string Who, int Period) key, string activity, string what, Week week, List<string> violations)
    {
        if (use.TryGetValue(key, out var other) && other != activity)
        {
            violations.Add($"{what} double-booked at {week.Label(key.Period)}: {other} and {activity}");
        }
        else
        {
            use[key] = activity;
        }
    }
}
