using System.Globalization;
using System.Text;

namespace Timetabling.Domain;

/// <summary>One cell of a personal timetable.</summary>
public sealed record TimetableCell(int Period, string ActivityId, string Subject, string Room, string With);

/// <summary>Read models over a solved timetable: what one group or one teacher does each period, and diffs.</summary>
public static class TimetableViews
{
    public static IReadOnlyList<TimetableCell> ForGroup(Problem problem, Timetable timetable, string groupId)
    {
        ArgumentNullException.ThrowIfNull(problem);
        ArgumentNullException.ThrowIfNull(timetable);
        if (problem.Groups.All(g => g.Id != groupId))
        {
            throw new KeyNotFoundException($"unknown group {groupId}");
        }

        var activities = problem.Activities.ToDictionary(a => a.Id, StringComparer.Ordinal);
        var cells = new List<TimetableCell>();
        foreach (var placement in timetable.Placements.Where(p => p.IsPlaced))
        {
            var activity = activities[placement.ActivityId];
            if (!activity.Groups.Contains(groupId, StringComparer.Ordinal))
            {
                continue;
            }

            var room = activity.Sessions.Count == 1 ? placement.Rooms[0] : $"{activity.Sessions.Count} rooms";
            var with = activity.Sessions.Count == 1 ? activity.Sessions[0].TeacherId : "options";
            for (var p = placement.Start; p < placement.Start + activity.Length; p++)
            {
                cells.Add(new TimetableCell(p, activity.Id, activity.Subject, room, with));
            }
        }

        return [.. cells.OrderBy(c => c.Period)];
    }

    public static IReadOnlyList<TimetableCell> ForTeacher(Problem problem, Timetable timetable, string teacherId)
    {
        ArgumentNullException.ThrowIfNull(problem);
        ArgumentNullException.ThrowIfNull(timetable);
        if (problem.Teachers.All(t => t.Id != teacherId))
        {
            throw new KeyNotFoundException($"unknown teacher {teacherId}");
        }

        var activities = problem.Activities.ToDictionary(a => a.Id, StringComparer.Ordinal);
        var cells = new List<TimetableCell>();
        foreach (var placement in timetable.Placements.Where(p => p.IsPlaced))
        {
            var activity = activities[placement.ActivityId];
            var k = activity.Sessions.ToList().FindIndex(s => s.TeacherId == teacherId);
            if (k < 0)
            {
                continue;
            }

            for (var p = placement.Start; p < placement.Start + activity.Length; p++)
            {
                cells.Add(new TimetableCell(p, activity.Id, activity.Subject, placement.Rooms[k], string.Join(' ', activity.Groups)));
            }
        }

        return [.. cells.OrderBy(c => c.Period)];
    }

    /// <summary>Activities whose start changed between two versions, for the "what moved" email to staff.</summary>
    public static IReadOnlyList<(string ActivityId, int From, int To)> Diff(Timetable before, Timetable after)
    {
        ArgumentNullException.ThrowIfNull(before);
        ArgumentNullException.ThrowIfNull(after);
        var old = before.Placements.ToDictionary(p => p.ActivityId, p => p.Start, StringComparer.Ordinal);
        return [.. after.Placements
            .Where(p => old.TryGetValue(p.ActivityId, out var s) && s != p.Start)
            .Select(p => (p.ActivityId, old[p.ActivityId], p.Start))
            .OrderBy(x => x.ActivityId, StringComparer.Ordinal)];
    }

    /// <summary>A fixed-width week grid for the console.</summary>
    public static string RenderGroup(Problem problem, Timetable timetable, string groupId)
    {
        ArgumentNullException.ThrowIfNull(problem);
        var week = problem.Week;
        var cells = ForGroup(problem, timetable, groupId).ToDictionary(c => c.Period);
        var text = new StringBuilder();
        text.Append(groupId.PadRight(5));
        for (var q = 0; q < week.PeriodsPerDay; q++)
        {
            text.Append(CultureInfo.InvariantCulture, $"| P{q + 1,-14}");
            if (q == week.LunchAfter)
            {
                text.Append("‖ ");
            }
        }

        text.AppendLine();
        for (var d = 0; d < week.Days; d++)
        {
            text.Append(Week.DayNames[d].PadRight(5));
            for (var q = 0; q < week.PeriodsPerDay; q++)
            {
                var label = cells.TryGetValue((d * week.PeriodsPerDay) + q, out var c) ? $"{Short(c.Subject)} {c.Room}" : "-";
                text.Append(CultureInfo.InvariantCulture, $"| {label,-15}");
                if (q == week.LunchAfter)
                {
                    text.Append("‖ ");
                }
            }

            text.AppendLine();
        }

        return text.ToString();
    }

    private static string Short(string subject) => subject.StartsWith("Option block ", StringComparison.Ordinal)
        ? "Opt " + subject[^1]
        : subject.Length > 9 ? subject[..9] : subject;
}
