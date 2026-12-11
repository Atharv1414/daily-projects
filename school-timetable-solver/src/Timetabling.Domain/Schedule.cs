namespace Timetabling.Domain;

/// <summary>
/// A partial timetable that is always free of hard-constraint violations: an activity is either placed with no
/// teacher, group or room clash, or it is unplaced (and penalised). Keeping the state feasible means the search
/// only ever trades soft penalties against the unplaced penalty, and any snapshot is a usable timetable.
///
/// Costs are kept per teacher-day and per group-day. A move marks the days it touches, applies its operations,
/// recomputes only those days and either commits or undoes, so a move costs O(days touched x periods per day)
/// instead of a full re-score.
/// </summary>
internal sealed class Schedule
{
    private readonly Instance _i;
    private readonly int[] _start;
    private readonly int[][] _rooms;
    private readonly int[] _teacherAt;
    private readonly int[] _groupAt;
    private readonly int[] _roomAt;
    private readonly int[] _teacherDayCost;
    private readonly int[] _groupDayCost;
    private readonly int[]? _reference;
    private readonly int[] _subjectScratch;

    // Move bookkeeping.
    private readonly List<int> _dirtyTeacherDays = [];
    private readonly List<int> _dirtyGroupDays = [];
    private readonly bool[] _teacherDayMarked;
    private readonly bool[] _groupDayMarked;
    private readonly List<(int Activity, int Start, int[] Rooms)> _undo = [];
    private readonly List<(int Activity, int Cost, bool WasUnplaced)> _activityBefore = [];
    private readonly bool[] _activityTouched;
    private bool _inMove;

    public Schedule(Instance instance, int[]? reference = null)
    {
        _i = instance;
        var a = instance.ActivityCount;
        _start = Enumerable.Repeat(-1, a).ToArray();
        _rooms = new int[a][];
        for (var k = 0; k < a; k++)
        {
            _rooms[k] = new int[instance.Teachers[k].Length];
        }

        _teacherAt = Enumerable.Repeat(-1, instance.TeacherIds.Length * instance.Periods).ToArray();
        _groupAt = Enumerable.Repeat(-1, instance.GroupIds.Length * instance.Periods).ToArray();
        _roomAt = Enumerable.Repeat(-1, instance.RoomIds.Length * instance.Periods).ToArray();
        _teacherDayCost = new int[instance.TeacherIds.Length * instance.Days];
        _groupDayCost = new int[instance.GroupIds.Length * instance.Days];
        _teacherDayMarked = new bool[_teacherDayCost.Length];
        _groupDayMarked = new bool[_groupDayCost.Length];
        _activityTouched = new bool[a];
        _subjectScratch = new int[instance.SubjectCount];
        _reference = reference;
        Total = Enumerable.Range(0, a).Sum(ActivityCost);
        Unplaced = a;
    }

    public int Total { get; private set; }

    public int Unplaced { get; private set; }

    public Instance Instance => _i;

    public int StartOf(int activity) => _start[activity];

    public IReadOnlyList<int> RoomsOf(int activity) => _rooms[activity];

    public int GroupAt(int group, int period) => _groupAt[(group * _i.Periods) + period];

    public int TeacherAt(int teacher, int period) => _teacherAt[(teacher * _i.Periods) + period];

    /// <summary>Activities that clash with <paramref name="activity"/> starting at <paramref name="start"/>
    /// on a teacher or group (rooms are handled separately because there is usually a spare room).</summary>
    public void Blockers(int activity, int start, List<int> into)
    {
        into.Clear();
        var p0 = start;
        var p1 = start + _i.Length[activity];
        foreach (var t in _i.Teachers[activity])
        {
            for (var p = p0; p < p1; p++)
            {
                var other = _teacherAt[(t * _i.Periods) + p];
                if (other >= 0 && other != activity && !into.Contains(other))
                {
                    into.Add(other);
                }
            }
        }

        foreach (var g in _i.Groups[activity])
        {
            for (var p = p0; p < p1; p++)
            {
                var other = _groupAt[(g * _i.Periods) + p];
                if (other >= 0 && other != activity && !into.Contains(other))
                {
                    into.Add(other);
                }
            }
        }
    }

    public bool IsFree(int activity, int start)
    {
        var p1 = start + _i.Length[activity];
        foreach (var t in _i.Teachers[activity])
        {
            for (var p = start; p < p1; p++)
            {
                var other = _teacherAt[(t * _i.Periods) + p];
                if (other >= 0 && other != activity)
                {
                    return false;
                }
            }
        }

        foreach (var g in _i.Groups[activity])
        {
            for (var p = start; p < p1; p++)
            {
                var other = _groupAt[(g * _i.Periods) + p];
                if (other >= 0 && other != activity)
                {
                    return false;
                }
            }
        }

        return true;
    }

    /// <summary>
    /// Picks one free room per session, largest class first: the teacher's home room if it fits, otherwise the
    /// smallest free room of the right kind that holds the class. Greedy rather than a full matching: the largest-first
    /// order makes it exact when room sizes are nested, which they are in practice.
    /// </summary>
    public int[]? FindRooms(int activity, int start)
    {
        var sessions = _i.Teachers[activity].Length;
        var chosen = new int[sessions];
        Array.Fill(chosen, -1);
        foreach (var k in _i.SessionOrder[activity])
        {
            var kind = _i.Kinds[activity][k];
            var size = _i.Sizes[activity][k];
            var home = _i.HomeRoom[_i.Teachers[activity][k]];
            var pick = -1;
            if (home >= 0 && _i.Problem.Rooms[home].Kind == kind && _i.RoomCapacity[home] >= size && RoomFree(home, activity, start, chosen))
            {
                pick = home;
            }
            else
            {
                foreach (var r in _i.RoomsOfKind[(int)kind])
                {
                    if (_i.RoomCapacity[r] >= size && RoomFree(r, activity, start, chosen))
                    {
                        pick = r;
                        break;
                    }
                }
            }

            if (pick < 0)
            {
                return null;
            }

            chosen[k] = pick;
        }

        return chosen;
    }

    /// <summary>True when <paramref name="room"/> is free for the whole of the activity at <paramref name="start"/>.</summary>
    public bool RoomAvailable(int room, int activity, int start) => RoomFree(room, activity, start, []);

    private bool RoomFree(int room, int activity, int start, int[] chosen)
    {
        if (Array.IndexOf(chosen, room) >= 0)
        {
            return false;
        }

        for (var p = start; p < start + _i.Length[activity]; p++)
        {
            var other = _roomAt[(room * _i.Periods) + p];
            if (other >= 0 && other != activity)
            {
                return false;
            }
        }

        return true;
    }

    // ---- moves ---------------------------------------------------------------------------------------------

    public void BeginMove()
    {
        if (_inMove)
        {
            throw new InvalidOperationException("A move is already open.");
        }

        _inMove = true;
        _undo.Clear();
        _activityBefore.Clear();
        _dirtyTeacherDays.Clear();
        _dirtyGroupDays.Clear();
    }

    /// <summary>Places a currently unplaced activity. Caller guarantees <see cref="IsFree"/> and free rooms.</summary>
    public void Place(int activity, int start, int[] rooms)
    {
        RequireMove();
        if (_start[activity] >= 0)
        {
            throw new InvalidOperationException($"Activity {_i.ActivityIds[activity]} is already placed.");
        }

        Touch(activity);
        _undo.Add((activity, -1, []));
        Write(activity, start, rooms);
        Mark(activity);
    }

    public void Unplace(int activity)
    {
        RequireMove();
        if (_start[activity] < 0)
        {
            return;
        }

        Touch(activity);
        Mark(activity);
        _undo.Add((activity, _start[activity], (int[])_rooms[activity].Clone()));
        Erase(activity);
    }

    /// <summary>The change in total cost if the open move were committed.</summary>
    public int Delta()
    {
        RequireMove();
        var delta = 0;
        foreach (var td in _dirtyTeacherDays)
        {
            delta += TeacherDayCost(td / _i.Days, td % _i.Days) - _teacherDayCost[td];
        }

        foreach (var gd in _dirtyGroupDays)
        {
            delta += GroupDayCost(gd / _i.Days, gd % _i.Days) - _groupDayCost[gd];
        }

        foreach (var (a, before, _) in _activityBefore)
        {
            delta += ActivityCost(a) - before;
        }

        return delta;
    }

    public void Commit()
    {
        RequireMove();
        var delta = 0;
        foreach (var td in _dirtyTeacherDays)
        {
            var cost = TeacherDayCost(td / _i.Days, td % _i.Days);
            delta += cost - _teacherDayCost[td];
            _teacherDayCost[td] = cost;
            _teacherDayMarked[td] = false;
        }

        foreach (var gd in _dirtyGroupDays)
        {
            var cost = GroupDayCost(gd / _i.Days, gd % _i.Days);
            delta += cost - _groupDayCost[gd];
            _groupDayCost[gd] = cost;
            _groupDayMarked[gd] = false;
        }

        var unplacedDelta = 0;
        foreach (var (a, before, wasUnplaced) in _activityBefore)
        {
            delta += ActivityCost(a) - before;
            unplacedDelta += (_start[a] < 0 ? 1 : 0) - (wasUnplaced ? 1 : 0);
            _activityTouched[a] = false;
        }

        Total += delta;
        Unplaced += unplacedDelta;
        _inMove = false;
    }

    public void Rollback()
    {
        RequireMove();
        for (var k = _undo.Count - 1; k >= 0; k--)
        {
            var (a, start, rooms) = _undo[k];
            if (_start[a] >= 0)
            {
                Erase(a);
            }

            if (start >= 0)
            {
                Write(a, start, rooms);
            }
        }

        foreach (var td in _dirtyTeacherDays)
        {
            _teacherDayMarked[td] = false;
        }

        foreach (var gd in _dirtyGroupDays)
        {
            _groupDayMarked[gd] = false;
        }

        foreach (var (a, _, _) in _activityBefore)
        {
            _activityTouched[a] = false;
        }

        _inMove = false;
    }

    /// <summary>Recomputes every cost from scratch. Used by tests to prove the incremental bookkeeping is exact.</summary>
    public int Rescore()
    {
        var total = 0;
        for (var t = 0; t < _i.TeacherIds.Length; t++)
        {
            for (var d = 0; d < _i.Days; d++)
            {
                total += TeacherDayCost(t, d);
            }
        }

        for (var g = 0; g < _i.GroupIds.Length; g++)
        {
            for (var d = 0; d < _i.Days; d++)
            {
                total += GroupDayCost(g, d);
            }
        }

        for (var a = 0; a < _i.ActivityCount; a++)
        {
            total += ActivityCost(a);
        }

        return total;
    }

    public int[] SnapshotStarts() => (int[])_start.Clone();

    public int[][] SnapshotRooms() => [.. _rooms.Select(r => (int[])r.Clone())];

    // ---- costs ---------------------------------------------------------------------------------------------

    private int ActivityCost(int a)
    {
        if (_start[a] < 0)
        {
            return _i.Weights.Unplaced * _i.Length[a] * _i.Teachers[a].Length;
        }

        return _reference is not null && _reference[a] >= 0 && _reference[a] != _start[a] ? _i.Weights.Moved : 0;
    }

    internal int TeacherDayCost(int t, int d)
    {
        var w = _i.Weights;
        var first = -1;
        var last = -1;
        var busy = 0;
        var changes = 0;
        var previousRoom = -1;
        var previousBusy = false;
        var baseIndex = (t * _i.Periods) + (d * _i.PerDay);
        for (var q = 0; q < _i.PerDay; q++)
        {
            var a = _teacherAt[baseIndex + q];
            if (a < 0)
            {
                previousBusy = false;
                continue;
            }

            busy++;
            if (first < 0)
            {
                first = q;
            }

            last = q;
            var room = _rooms[a][_i.SessionOf(a, t)];
            if (previousBusy && room != previousRoom)
            {
                changes++;
            }

            previousRoom = room;
            previousBusy = true;
        }

        if (busy == 0)
        {
            return 0;
        }

        var gaps = last - first + 1 - busy;
        var over = Math.Max(0, busy - _i.TeacherMaxPerDay[t]);
        return (gaps * w.TeacherGap) + (over * w.OverDailyMax) + (changes * w.RoomChange);
    }

    internal int GroupDayCost(int g, int d)
    {
        var w = _i.Weights;
        var repeats = 0;
        var afternoon = 0;
        var baseIndex = (g * _i.Periods) + (d * _i.PerDay);
        for (var q = 0; q < _i.PerDay; q++)
        {
            var p = (d * _i.PerDay) + q;
            var a = _groupAt[baseIndex + q];
            if (a < 0 || _start[a] != p)
            {
                continue;
            }

            if (_subjectScratch[_i.Subject[a]]++ > 0)
            {
                repeats++;
            }

            if (_i.Morning[a] && _i.Week.IsAfternoon(p))
            {
                afternoon++;
            }
        }

        for (var q = 0; q < _i.PerDay; q++)
        {
            var a = _groupAt[baseIndex + q];
            if (a >= 0)
            {
                _subjectScratch[_i.Subject[a]] = 0;
            }
        }

        return (repeats * w.SameSubjectSameDay) + (afternoon * w.CoreInAfternoon);
    }

    // ---- internals -----------------------------------------------------------------------------------------

    private void RequireMove()
    {
        if (!_inMove)
        {
            throw new InvalidOperationException("Call BeginMove first.");
        }
    }

    private void Touch(int a)
    {
        if (!_activityTouched[a])
        {
            _activityTouched[a] = true;
            _activityBefore.Add((a, ActivityCost(a), _start[a] < 0));
        }
    }

    /// <summary>Marks the teacher-days and group-days the activity occupies at its current position.</summary>
    private void Mark(int a)
    {
        var s = _start[a];
        if (s < 0)
        {
            return;
        }

        var d = _i.Week.Day(s);
        foreach (var t in _i.Teachers[a])
        {
            var key = (t * _i.Days) + d;
            if (!_teacherDayMarked[key])
            {
                _teacherDayMarked[key] = true;
                _dirtyTeacherDays.Add(key);
            }
        }

        foreach (var g in _i.Groups[a])
        {
            var key = (g * _i.Days) + d;
            if (!_groupDayMarked[key])
            {
                _groupDayMarked[key] = true;
                _dirtyGroupDays.Add(key);
            }
        }
    }

    private void Write(int a, int start, int[] rooms)
    {
        _start[a] = start;
        Array.Copy(rooms, _rooms[a], rooms.Length);
        for (var p = start; p < start + _i.Length[a]; p++)
        {
            foreach (var t in _i.Teachers[a])
            {
                _teacherAt[(t * _i.Periods) + p] = a;
            }

            foreach (var g in _i.Groups[a])
            {
                _groupAt[(g * _i.Periods) + p] = a;
            }

            foreach (var r in rooms)
            {
                _roomAt[(r * _i.Periods) + p] = a;
            }
        }
    }

    private void Erase(int a)
    {
        var start = _start[a];
        for (var p = start; p < start + _i.Length[a]; p++)
        {
            foreach (var t in _i.Teachers[a])
            {
                _teacherAt[(t * _i.Periods) + p] = -1;
            }

            foreach (var g in _i.Groups[a])
            {
                _groupAt[(g * _i.Periods) + p] = -1;
            }

            foreach (var r in _rooms[a])
            {
                _roomAt[(r * _i.Periods) + p] = -1;
            }
        }

        _start[a] = -1;
    }
}
