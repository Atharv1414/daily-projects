namespace Timetabling.Domain;

/// <summary>
/// The problem compiled to integer indices so the search loop does array lookups instead of dictionary lookups.
/// Built once per solve; read-only afterwards.
/// </summary>
internal sealed class Instance
{
    public Instance(Problem problem)
    {
        ProblemValidator.ThrowIfInvalid(problem);
        Problem = problem;
        Week = problem.Week;
        Weights = problem.Weights;
        Periods = Week.Count;
        Days = Week.Days;
        PerDay = Week.PeriodsPerDay;

        TeacherIds = [.. problem.Teachers.Select(t => t.Id)];
        RoomIds = [.. problem.Rooms.Select(r => r.Id)];
        GroupIds = [.. problem.Groups.Select(g => g.Id)];
        ActivityIds = [.. problem.Activities.Select(a => a.Id)];
        TeacherIndex = Index(TeacherIds);
        RoomIndex = Index(RoomIds);
        GroupIndex = Index(GroupIds);
        ActivityIndex = Index(ActivityIds);

        var subjects = Index([.. problem.Activities.Select(a => a.Subject).Distinct(StringComparer.Ordinal).Order(StringComparer.Ordinal)]);
        SubjectCount = subjects.Count;

        RoomCapacity = [.. problem.Rooms.Select(r => r.Capacity)];
        RoomsOfKind = [.. Enum.GetValues<RoomKind>().Select(kind => problem.Rooms
            .Select((r, i) => (r, i)).Where(x => x.r.Kind == kind).OrderBy(x => x.r.Capacity).ThenBy(x => x.i).Select(x => x.i).ToArray())];
        TeacherMaxPerDay = [.. problem.Teachers.Select(t => t.MaxPerDay)];
        HomeRoom = [.. problem.Teachers.Select(t => t.HomeRoom is null ? -1 : RoomIndex[t.HomeRoom])];
        TeacherUnavailable = new bool[TeacherIds.Length * Periods];
        for (var t = 0; t < problem.Teachers.Count; t++)
        {
            foreach (var p in problem.Teachers[t].Unavailable)
            {
                TeacherUnavailable[(t * Periods) + p] = true;
            }
        }

        var count = problem.Activities.Count;
        Length = new int[count];
        Teachers = new int[count][];
        Groups = new int[count][];
        Kinds = new RoomKind[count][];
        Sizes = new int[count][];
        SessionOrder = new int[count][];
        Subject = new int[count];
        Morning = new bool[count];
        Pinned = new int[count];
        Starts = new int[count][];
        for (var a = 0; a < count; a++)
        {
            var activity = problem.Activities[a];
            Length[a] = activity.Length;
            Teachers[a] = [.. activity.Sessions.Select(s => TeacherIndex[s.TeacherId])];
            Groups[a] = [.. activity.Groups.Select(g => GroupIndex[g])];
            Kinds[a] = [.. activity.Sessions.Select(s => s.RoomKind)];
            Sizes[a] = [.. activity.Sessions.Select(s => s.Size)];
            SessionOrder[a] = [.. Enumerable.Range(0, activity.Sessions.Count).OrderByDescending(k => activity.Sessions[k].Size).ThenBy(k => k)];
            Subject[a] = subjects[activity.Subject];
            Morning[a] = activity.MorningPreferred;
            Pinned[a] = activity.PinnedStart ?? -1;
            Starts[a] = [.. LegalStarts(a)];
        }
    }

    public Problem Problem { get; }

    public Week Week { get; }

    public SoftWeights Weights { get; }

    public int Periods { get; }

    public int Days { get; }

    public int PerDay { get; }

    public int SubjectCount { get; }

    public string[] TeacherIds { get; }

    public string[] RoomIds { get; }

    public string[] GroupIds { get; }

    public string[] ActivityIds { get; }

    public Dictionary<string, int> TeacherIndex { get; }

    public Dictionary<string, int> RoomIndex { get; }

    public Dictionary<string, int> GroupIndex { get; }

    public Dictionary<string, int> ActivityIndex { get; }

    public int[] RoomCapacity { get; }

    public int[][] RoomsOfKind { get; }

    public int[] TeacherMaxPerDay { get; }

    public int[] HomeRoom { get; }

    public bool[] TeacherUnavailable { get; }

    public int[] Length { get; }

    public int[][] Teachers { get; }

    public int[][] Groups { get; }

    public RoomKind[][] Kinds { get; }

    public int[][] Sizes { get; }

    /// <summary>Sessions largest first, so the biggest class gets first pick of the rooms.</summary>
    public int[][] SessionOrder { get; }

    public int[] Subject { get; }

    public bool[] Morning { get; }

    public int[] Pinned { get; }

    /// <summary>Starts that respect the week shape, breaks and every teacher's availability.</summary>
    public int[][] Starts { get; }

    public int ActivityCount => Length.Length;

    public int SessionOf(int activity, int teacher) => Array.IndexOf(Teachers[activity], teacher);

    private IEnumerable<int> LegalStarts(int a)
    {
        if (Pinned[a] >= 0)
        {
            yield return Pinned[a];
            yield break;
        }

        for (var s = 0; s < Periods; s++)
        {
            if (!Week.CanStart(s, Length[a]))
            {
                continue;
            }

            var ok = true;
            foreach (var t in Teachers[a])
            {
                for (var p = s; p < s + Length[a] && ok; p++)
                {
                    ok = !TeacherUnavailable[(t * Periods) + p];
                }
            }

            if (ok)
            {
                yield return s;
            }
        }
    }

    private static Dictionary<string, int> Index(string[] ids)
    {
        var map = new Dictionary<string, int>(StringComparer.Ordinal);
        for (var i = 0; i < ids.Length; i++)
        {
            map[ids[i]] = i;
        }

        return map;
    }
}
