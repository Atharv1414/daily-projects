namespace Timetabling.Domain;

public enum CoverKind
{
    Supervisor,
    Specialist,
    Teacher,
    Supply,
}

public sealed record CoverAssignment(string ActivityId, string AbsentTeacherId, string Subject, int Start, int Length, string? CoverId, CoverKind Kind, int Cost);

public sealed record CoverPlan(int Day, IReadOnlyList<CoverAssignment> Assignments, int Cost)
{
    public int SupplyNeeded => Assignments.Count(a => a.Kind == CoverKind.Supply);
}

/// <summary>Cover policy. <see cref="SupervisorDailyCap"/> counts periods (a double lesson is two);
/// <see cref="TeacherDailyCap"/> counts lessons.</summary>
public sealed record CoverRules(
    int SupervisorDailyCap = 5,
    int TeacherDailyCap = 1,
    int ProtectedFreePeriods = 2,
    int SupervisorCost = 1,
    int TeacherCost = 20,
    int SpecialistDiscount = 8,
    int PerPreviousCover = 4,
    int SupplyCost = 100);

/// <summary>
/// Plans cover for absent teachers on one day. Each lesson an absent teacher should have taught is a job; staff
/// who are in school and free for the whole lesson are candidates. Cover supervisors go first; teachers may cover
/// one lesson a day and only if they keep two free periods (their protected planning time); the cost rises with
/// the cover each teacher has already done this term, so it is shared fairly; a subject specialist is preferred.
/// Lessons that start together are assigned as one optimal matching (Hungarian algorithm), period by period.
/// </summary>
public static class CoverPlanner
{
    private const int Forbidden = 1_000_000;

    public static CoverPlan Plan(
        Problem problem,
        Timetable timetable,
        IReadOnlyCollection<string> absent,
        int day,
        IReadOnlyDictionary<string, int> coverSoFar,
        CoverRules? rules = null)
    {
        ArgumentNullException.ThrowIfNull(problem);
        ArgumentNullException.ThrowIfNull(timetable);
        ArgumentNullException.ThrowIfNull(absent);
        ArgumentNullException.ThrowIfNull(coverSoFar);
        rules ??= new CoverRules();
        var week = problem.Week;
        if (day < 0 || day >= week.Days)
        {
            throw new ArgumentOutOfRangeException(nameof(day), $"day must be 0-{week.Days - 1}");
        }

        var unknown = absent.Where(id => problem.Teachers.All(t => t.Id != id)).ToList();
        if (unknown.Count > 0)
        {
            throw new ArgumentException($"unknown teacher(s): {string.Join(", ", unknown)}", nameof(absent));
        }

        var absentSet = absent.ToHashSet(StringComparer.Ordinal);
        var activities = problem.Activities.ToDictionary(a => a.Id, StringComparer.Ordinal);
        var dayStart = day * week.PeriodsPerDay;
        var dayEnd = dayStart + week.PeriodsPerDay;

        // Who is teaching when, today.
        var busy = problem.Teachers.ToDictionary(t => t.Id, _ => new bool[week.PeriodsPerDay], StringComparer.Ordinal);
        var jobs = new List<(Activity Activity, string Absent, int Start, string Subject)>();
        foreach (var placement in timetable.Placements.Where(p => p.IsPlaced && p.Start >= dayStart && p.Start < dayEnd))
        {
            var activity = activities[placement.ActivityId];
            foreach (var session in activity.Sessions)
            {
                for (var p = placement.Start; p < placement.Start + activity.Length; p++)
                {
                    busy[session.TeacherId][p - dayStart] = true;
                }

                if (absentSet.Contains(session.TeacherId))
                {
                    jobs.Add((activity, session.TeacherId, placement.Start, session.Subject ?? activity.Subject));
                }
            }
        }

        var staff = problem.Teachers.Where(t => !absentSet.Contains(t.Id)).ToList();
        var freeToday = staff.ToDictionary(
            t => t.Id,
            t => Enumerable.Range(dayStart, week.PeriodsPerDay).Count(p => !t.Unavailable.Contains(p) && !busy[t.Id][p - dayStart]),
            StringComparer.Ordinal);
        var coversToday = staff.ToDictionary(t => t.Id, _ => 0, StringComparer.Ordinal); // lessons covered today
        var periodsToday = staff.ToDictionary(t => t.Id, _ => 0, StringComparer.Ordinal); // periods covered today

        var assignments = new List<CoverAssignment>();
        foreach (var batch in jobs.OrderBy(j => j.Start).ThenBy(j => j.Activity.Id, StringComparer.Ordinal).GroupBy(j => j.Start))
        {
            var batchJobs = batch.ToList();
            var n = batchJobs.Count;
            var m = staff.Count + n; // one supply column per job, so every job can always be covered
            var cost = new int[n, m];
            for (var j = 0; j < n; j++)
            {
                var (activity, _, start, subject) = batchJobs[j];
                for (var c = 0; c < staff.Count; c++)
                {
                    cost[j, c] = CandidateCost(staff[c], activity.Length, subject, start, dayStart, busy, freeToday, coversToday, periodsToday, coverSoFar, rules);
                }

                for (var c = staff.Count; c < m; c++)
                {
                    cost[j, c] = rules.SupplyCost;
                }
            }

            var match = Hungarian.Solve(cost);
            for (var j = 0; j < n; j++)
            {
                var (activity, teacherAway, start, subject) = batchJobs[j];
                var c = match[j];
                if (c >= staff.Count || cost[j, c] >= Forbidden)
                {
                    assignments.Add(new CoverAssignment(activity.Id, teacherAway, subject, start, activity.Length, null, CoverKind.Supply, rules.SupplyCost));
                    continue;
                }

                var cover = staff[c];
                for (var p = start; p < start + activity.Length; p++)
                {
                    busy[cover.Id][p - dayStart] = true;
                }

                coversToday[cover.Id]++;
                periodsToday[cover.Id] += activity.Length;
                freeToday[cover.Id] -= activity.Length;
                var kind = cover.CoverSupervisor ? CoverKind.Supervisor
                    : cover.Subjects.Contains(subject, StringComparer.Ordinal) ? CoverKind.Specialist : CoverKind.Teacher;
                assignments.Add(new CoverAssignment(activity.Id, teacherAway, subject, start, activity.Length, cover.Id, kind, cost[j, c]));
            }
        }

        return new CoverPlan(day, assignments, assignments.Sum(a => a.Cost));
    }

    private static int CandidateCost(
        Teacher candidate,
        int length,
        string subject,
        int start,
        int dayStart,
        Dictionary<string, bool[]> busy,
        Dictionary<string, int> freeToday,
        Dictionary<string, int> coversToday,
        Dictionary<string, int> periodsToday,
        IReadOnlyDictionary<string, int> coverSoFar,
        CoverRules rules)
    {
        for (var p = start; p < start + length; p++)
        {
            if (candidate.Unavailable.Contains(p) || busy[candidate.Id][p - dayStart])
            {
                return Forbidden;
            }
        }

        if (candidate.CoverSupervisor)
        {
            return periodsToday[candidate.Id] + length > rules.SupervisorDailyCap ? Forbidden : rules.SupervisorCost * length;
        }

        if (coversToday[candidate.Id] >= rules.TeacherDailyCap || freeToday[candidate.Id] - length < rules.ProtectedFreePeriods)
        {
            return Forbidden;
        }

        var specialist = candidate.Subjects.Contains(subject, StringComparer.Ordinal);
        return rules.TeacherCost + (rules.PerPreviousCover * coverSoFar.GetValueOrDefault(candidate.Id)) - (specialist ? rules.SpecialistDiscount : 0);
    }
}

/// <summary>Minimum-cost assignment of n rows to distinct columns of an n x m matrix (n &lt;= m), O(n^2 m).</summary>
public static class Hungarian
{
    public static int[] Solve(int[,] cost)
    {
        ArgumentNullException.ThrowIfNull(cost);
        var n = cost.GetLength(0);
        var m = cost.GetLength(1);
        if (n > m)
        {
            throw new ArgumentException("needs at least as many columns as rows", nameof(cost));
        }

        // Potentials u (rows) and v (columns), 1-based with a virtual column 0 (classic shortest-augmenting-path form).
        var u = new long[n + 1];
        var v = new long[m + 1];
        var rowOfColumn = new int[m + 1];
        var way = new int[m + 1];
        for (var i = 1; i <= n; i++)
        {
            rowOfColumn[0] = i;
            var column = 0;
            var minv = Enumerable.Repeat(long.MaxValue, m + 1).ToArray();
            var used = new bool[m + 1];
            do
            {
                used[column] = true;
                var row = rowOfColumn[column];
                var delta = long.MaxValue;
                var next = 0;
                for (var j = 1; j <= m; j++)
                {
                    if (used[j])
                    {
                        continue;
                    }

                    var reduced = cost[row - 1, j - 1] - u[row] - v[j];
                    if (reduced < minv[j])
                    {
                        minv[j] = reduced;
                        way[j] = column;
                    }

                    if (minv[j] < delta)
                    {
                        delta = minv[j];
                        next = j;
                    }
                }

                for (var j = 0; j <= m; j++)
                {
                    if (used[j])
                    {
                        u[rowOfColumn[j]] += delta;
                        v[j] -= delta;
                    }
                    else
                    {
                        minv[j] -= delta;
                    }
                }

                column = next;
            }
            while (rowOfColumn[column] != 0);

            do
            {
                var previous = way[column];
                rowOfColumn[column] = rowOfColumn[previous];
                column = previous;
            }
            while (column != 0);
        }

        var assignment = new int[n];
        for (var j = 1; j <= m; j++)
        {
            if (rowOfColumn[j] != 0)
            {
                assignment[rowOfColumn[j] - 1] = j - 1;
            }
        }

        return assignment;
    }
}
