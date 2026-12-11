namespace Timetabling.Domain;

/// <summary>The kind of room a lesson needs. A lesson can only go in a room of the same kind.</summary>
public enum RoomKind
{
    General,
    Science,
    Computing,
    Art,
    Music,
    Drama,
    Technology,
    Sports,
}

/// <summary>
/// The teaching week: <see cref="Days"/> days of <see cref="PeriodsPerDay"/> periods. A double lesson may not run
/// across a break, so <see cref="BreaksAfter"/> lists the periods of the day (0-based) that are followed by a break.
/// Periods are numbered across the week: period <c>p</c> is on day <c>p / PeriodsPerDay</c>.
/// </summary>
public sealed record Week(int Days, int PeriodsPerDay, IReadOnlyList<int> BreaksAfter, int LunchAfter)
{
    public int Count => Days * PeriodsPerDay;

    public int Day(int period) => period / PeriodsPerDay;

    public int PeriodOfDay(int period) => period % PeriodsPerDay;

    /// <summary>True when the period is after lunch (used by the "core subjects in the morning" preference).</summary>
    public bool IsAfternoon(int period) => PeriodOfDay(period) > LunchAfter;

    /// <summary>True when a lesson of <paramref name="length"/> periods can start at <paramref name="start"/>:
    /// it stays inside one day and does not cross a break or lunch.</summary>
    public bool CanStart(int start, int length)
    {
        if (start < 0 || length < 1 || start + length > Count || Day(start) != Day(start + length - 1))
        {
            return false;
        }

        for (var p = start; p < start + length - 1; p++)
        {
            var ofDay = PeriodOfDay(p);
            if (ofDay == LunchAfter || BreaksAfter.Contains(ofDay))
            {
                return false;
            }
        }

        return true;
    }

    public string Label(int period) => $"{DayNames[Day(period) % DayNames.Length]} P{PeriodOfDay(period) + 1}";

    public static readonly string[] DayNames = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

    /// <summary>A common UK secondary week: five days of six periods, break after P2, lunch after P4.</summary>
    public static Week SixPeriodDay { get; } = new(5, 6, [1], 3);
}

/// <summary>A member of staff. Part-time teachers list the periods they are not in school.
/// Cover supervisors teach nothing but can cover absent colleagues.</summary>
public sealed record Teacher(
    string Id,
    string Name,
    IReadOnlyList<string> Subjects,
    int MaxPerDay,
    IReadOnlyList<int> Unavailable,
    string? HomeRoom = null,
    bool CoverSupervisor = false);

public sealed record Room(string Id, RoomKind Kind, int Capacity);

/// <summary>A tutor group (for example 9C). Students in a group are timetabled together.</summary>
public sealed record Group(string Id, int Year, int Size);

/// <summary>One class inside an activity: a teacher, the room kind it needs and how many students attend.
/// <see cref="Subject"/> is set for option-block classes, where each session teaches a different subject.</summary>
public sealed record Session(string TeacherId, RoomKind RoomKind, int Size, string? Subject = null);

/// <summary>
/// One weekly lesson to place. Most activities have one session (9C Maths with Ms Khan). A Year 10 option block
/// is a single activity with many sessions: every Year 10 group is released at the same time and split across
/// six subject classes, each with its own teacher and room.
/// </summary>
public sealed record Activity(
    string Id,
    string Subject,
    IReadOnlyList<string> Groups,
    IReadOnlyList<Session> Sessions,
    int Length = 1,
    bool MorningPreferred = false,
    int? PinnedStart = null);

/// <summary>Weights of the soft constraints. Hard constraints are never traded against these.</summary>
public sealed record SoftWeights(
    int SameSubjectSameDay = 12,
    int TeacherGap = 2,
    int OverDailyMax = 25,
    int CoreInAfternoon = 2,
    int RoomChange = 1,
    int Moved = 6,
    int Unplaced = 1000);

public sealed record Problem(
    string Name,
    Week Week,
    IReadOnlyList<Teacher> Teachers,
    IReadOnlyList<Room> Rooms,
    IReadOnlyList<Group> Groups,
    IReadOnlyList<Activity> Activities,
    SoftWeights Weights);

/// <summary>Where an activity went: its first period (or -1 when unplaced) and one room per session.</summary>
public sealed record Placement(string ActivityId, int Start, IReadOnlyList<string> Rooms)
{
    public bool IsPlaced => Start >= 0;
}

/// <summary>The soft-constraint penalties, broken down so a timetabler can see what the score is made of.</summary>
public sealed record CostBreakdown(
    int Unplaced,
    int SameSubjectSameDay,
    int TeacherGaps,
    int OverDailyMax,
    int CoreInAfternoon,
    int RoomChanges,
    int Moved,
    int Total);

public sealed record Timetable(IReadOnlyList<Placement> Placements, CostBreakdown Cost);
