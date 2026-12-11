using System.Diagnostics;

namespace Timetabling.Domain;

public sealed record SolverOptions
{
    public int Seed { get; init; } = 1;

    /// <summary>Iterations of the improvement phase. Zero gives the greedy construction alone (the baseline).</summary>
    public long Iterations { get; init; } = 400_000;

    /// <summary>Safety cap on wall-clock time; the iteration count is what makes runs reproducible.</summary>
    public TimeSpan TimeLimit { get; init; } = TimeSpan.FromMinutes(2);

    public double StartTemperature { get; init; } = 8.0;

    public double EndTemperature { get; init; } = 0.05;

    /// <summary>Most activities an ejection move may knock out to make room (an option block may always
    /// knock out one lesson per group it releases, plus one).</summary>
    public int MaxEjections { get; init; } = 3;

    public int ProgressEvery { get; init; } = 20_000;
}

public sealed record SolveProgress(long Iteration, long TotalIterations, int BestCost, int CurrentCost, int Unplaced);

public sealed record SolveStats(
    long Iterations,
    TimeSpan Elapsed,
    int ConstructionCost,
    int ConstructionUnplaced,
    int FinalCost,
    int Unplaced,
    long Accepted,
    long Ejections,
    int Moved,
    bool Cancelled);

public sealed record SolveResult(Timetable Timetable, SolveStats Stats);

/// <summary>
/// Two phases. A greedy construction places the hardest activities first (most sessions, longest, fewest legal
/// starts) at their cheapest feasible start. Simulated annealing then improves it with three moves:
/// <list type="bullet">
/// <item><b>Relocate</b>: move one activity to a free legal start.</item>
/// <item><b>Block swap</b>: exchange an activity with whatever its groups are doing at another time. Groups are
/// timetabled every period, so a plain relocate almost never finds a free slot; the swap is the workhorse.</item>
/// <item><b>Eject</b>: force an activity (usually an unplaced one) into a start, knocking out up to
/// <see cref="SolverOptions.MaxEjections"/> blockers, then re-place the blockers where they fit.</item>
/// </list>
/// Every state is hard-feasible; unplaced activities carry a large penalty, so the search trades them off first.
/// </summary>
public static class Solver
{
    public static SolveResult Solve(
        Problem problem,
        SolverOptions? options = null,
        IReadOnlyList<Placement>? reference = null,
        IProgress<SolveProgress>? progress = null,
        CancellationToken cancellationToken = default)
    {
        options ??= new SolverOptions();
        var instance = new Instance(problem);
        var referenceStarts = reference is null ? null : ReferenceStarts(instance, reference);
        var schedule = new Schedule(instance, referenceStarts);
        var rng = new Random(options.Seed);
        var clock = Stopwatch.StartNew();

        Construct(schedule, rng, referenceStarts);
        var constructionCost = schedule.Total;
        var constructionUnplaced = schedule.Unplaced;

        var search = new Search(schedule, rng, options);
        var cancelled = search.Run(clock, progress, cancellationToken);
        var starts = search.BestStarts;
        var rooms = search.BestRooms;

        var placements = new List<Placement>(instance.ActivityCount);
        for (var a = 0; a < instance.ActivityCount; a++)
        {
            placements.Add(new Placement(
                instance.ActivityIds[a],
                starts[a],
                starts[a] < 0 ? [] : [.. rooms[a].Select(r => instance.RoomIds[r])]));
        }

        var check = TimetableChecker.Check(problem, placements, reference);
        if (check.Violations.Count > 0)
        {
            throw new InvalidOperationException("Solver produced a timetable with hard violations: " + check.Violations[0]);
        }

        var stats = new SolveStats(
            search.Iterations,
            clock.Elapsed,
            constructionCost,
            constructionUnplaced,
            check.Cost.Total,
            check.UnplacedCount,
            search.Accepted,
            search.Ejections,
            check.MovedCount,
            cancelled);
        return new SolveResult(new Timetable(placements, check.Cost), stats);
    }

    internal static int[] ReferenceStarts(Instance instance, IReadOnlyList<Placement> reference)
    {
        var starts = Enumerable.Repeat(-1, instance.ActivityCount).ToArray();
        foreach (var placement in reference)
        {
            if (instance.ActivityIndex.TryGetValue(placement.ActivityId, out var a))
            {
                starts[a] = placement.Start;
            }
        }

        return starts;
    }

    /// <summary>Greedy construction. With a reference timetable it first keeps every activity that still fits
    /// where it was (minimal disruption), then places the rest.</summary>
    internal static void Construct(Schedule schedule, Random rng, int[]? reference)
    {
        var i = schedule.Instance;
        if (reference is not null)
        {
            for (var a = 0; a < i.ActivityCount; a++)
            {
                var s = reference[a];
                if (s >= 0 && i.Starts[a].Contains(s) && schedule.IsFree(a, s) && schedule.FindRooms(a, s) is { } kept)
                {
                    schedule.BeginMove();
                    schedule.Place(a, s, kept);
                    schedule.Commit();
                }
            }
        }

        var order = Enumerable.Range(0, i.ActivityCount)
            .Where(a => schedule.StartOf(a) < 0)
            .OrderByDescending(a => i.Pinned[a] >= 0)
            .ThenByDescending(a => i.Teachers[a].Length)
            .ThenByDescending(a => i.Length[a])
            .ThenBy(a => i.Starts[a].Length)
            .ThenBy(a => a)
            .ToList();
        foreach (var a in order)
        {
            var bestStart = -1;
            var bestDelta = int.MaxValue;
            int[]? bestRooms = null;
            foreach (var s in i.Starts[a])
            {
                if (!schedule.IsFree(a, s) || schedule.FindRooms(a, s) is not { } rooms)
                {
                    continue;
                }

                schedule.BeginMove();
                schedule.Place(a, s, rooms);
                var delta = schedule.Delta();
                schedule.Rollback();
                if (delta < bestDelta || (delta == bestDelta && rng.Next(2) == 0))
                {
                    (bestStart, bestDelta, bestRooms) = (s, delta, rooms);
                }
            }

            if (bestRooms is not null)
            {
                schedule.BeginMove();
                schedule.Place(a, bestStart, bestRooms);
                schedule.Commit();
            }
        }
    }

    private sealed class Search(Schedule schedule, Random rng, SolverOptions options)
    {
        private readonly Instance _i = schedule.Instance;
        private readonly List<int> _blockers = [];
        private readonly List<int> _scratch = [];
        private readonly List<int> _movable = [.. Enumerable.Range(0, schedule.Instance.ActivityCount).Where(a => schedule.Instance.Pinned[a] < 0)];

        public int[] BestStarts { get; private set; } = schedule.SnapshotStarts();

        public int[][] BestRooms { get; private set; } = schedule.SnapshotRooms();

        public long Iterations { get; private set; }

        public long Accepted { get; private set; }

        public long Ejections { get; private set; }

        public bool Run(Stopwatch clock, IProgress<SolveProgress>? progress, CancellationToken ct)
        {
            var best = schedule.Total;
            if (options.Iterations <= 0 || _movable.Count == 0)
            {
                return false;
            }

            var cooling = Math.Pow(options.EndTemperature / options.StartTemperature, 1.0 / options.Iterations);
            var temperature = options.StartTemperature;
            for (long k = 0; k < options.Iterations; k++)
            {
                if ((k & 1023) == 0 && (ct.IsCancellationRequested || clock.Elapsed > options.TimeLimit))
                {
                    return ct.IsCancellationRequested;
                }

                Iterations = k + 1;
                temperature *= cooling;
                if (progress is not null && options.ProgressEvery > 0 && Iterations % options.ProgressEvery == 0)
                {
                    progress.Report(new SolveProgress(Iterations, options.Iterations, best, schedule.Total, schedule.Unplaced));
                }

                if (!Propose())
                {
                    continue;
                }

                var delta = schedule.Delta();
                if (delta <= 0 || rng.NextDouble() < Math.Exp(-delta / temperature))
                {
                    schedule.Commit();
                    Accepted++;
                    if (schedule.Total < best)
                    {
                        best = schedule.Total;
                        BestStarts = schedule.SnapshotStarts();
                        BestRooms = schedule.SnapshotRooms();
                    }
                }
                else
                {
                    schedule.Rollback();
                }
            }

            return false;
        }

        /// <summary>Opens a move and applies it. Returns false (with the move rolled back) when it is not legal.</summary>
        private bool Propose()
        {
            var roll = rng.NextDouble();
            if (schedule.Unplaced > 0 && roll < 0.35)
            {
                var unplaced = PickUnplaced();
                return unplaced >= 0 && Eject(unplaced);
            }

            var a = _movable[rng.Next(_movable.Count)];
            if (schedule.StartOf(a) < 0)
            {
                return Eject(a);
            }

            return roll switch
            {
                < 0.55 => Relocate(a),
                < 0.95 => BlockSwap(a),
                _ => Eject(a),
            };
        }

        private int PickUnplaced()
        {
            var offset = rng.Next(_movable.Count);
            for (var k = 0; k < _movable.Count; k++)
            {
                var a = _movable[(offset + k) % _movable.Count];
                if (schedule.StartOf(a) < 0)
                {
                    return a;
                }
            }

            return -1;
        }

        private int RandomStart(int a)
        {
            var starts = _i.Starts[a];
            return starts.Length == 0 ? -1 : starts[rng.Next(starts.Length)];
        }

        private bool Relocate(int a)
        {
            var s = RandomStart(a);
            if (s < 0 || s == schedule.StartOf(a) || !schedule.IsFree(a, s))
            {
                return false;
            }

            schedule.BeginMove();
            schedule.Unplace(a);
            if (schedule.FindRooms(a, s) is not { } rooms)
            {
                schedule.Rollback();
                return false;
            }

            schedule.Place(a, s, rooms);
            return true;
        }

        /// <summary>
        /// Moves <paramref name="a"/> to a new start and shifts whatever its groups were doing there into the
        /// window it left, keeping their relative order. Covers single-single, double-double and double-two-singles.
        /// </summary>
        private bool BlockSwap(int a)
        {
            var from = schedule.StartOf(a);
            var to = RandomStart(a);
            var length = _i.Length[a];
            if (to < 0 || to == from || Math.Abs(to - from) < length)
            {
                return false;
            }

            _scratch.Clear();
            foreach (var g in _i.Groups[a])
            {
                for (var p = to; p < to + length; p++)
                {
                    var b = schedule.GroupAt(g, p);
                    if (b < 0 || _scratch.Contains(b))
                    {
                        continue;
                    }

                    var bs = schedule.StartOf(b);
                    if (_i.Pinned[b] >= 0 || bs < to || bs + _i.Length[b] > to + length)
                    {
                        return false; // straddles the window or cannot move
                    }

                    _scratch.Add(b);
                }
            }

            var offset = from - to;
            foreach (var b in _scratch)
            {
                var target = schedule.StartOf(b) + offset;
                if (Array.IndexOf(_i.Starts[b], target) < 0)
                {
                    return false;
                }
            }

            schedule.BeginMove();
            var targets = _scratch.Select(b => schedule.StartOf(b) + offset).ToArray();
            schedule.Unplace(a);
            foreach (var b in _scratch)
            {
                schedule.Unplace(b);
            }

            if (!TryPlace(a, to))
            {
                schedule.Rollback();
                return false;
            }

            for (var k = 0; k < _scratch.Count; k++)
            {
                if (!TryPlace(_scratch[k], targets[k]))
                {
                    schedule.Rollback();
                    return false;
                }
            }

            return true;
        }

        private bool Eject(int a)
        {
            var s = RandomStart(a);
            if (s < 0 || s == schedule.StartOf(a))
            {
                return false;
            }

            schedule.Blockers(a, s, _blockers);
            if (_blockers.Count > Math.Max(options.MaxEjections, _i.Groups[a].Length + 1) || _blockers.Any(b => _i.Pinned[b] >= 0))
            {
                return false;
            }

            schedule.BeginMove();
            schedule.Unplace(a);
            var ejected = _blockers.ToArray();
            foreach (var b in ejected)
            {
                schedule.Unplace(b);
            }

            if (!TryPlace(a, s))
            {
                schedule.Rollback();
                return false;
            }

            Ejections += ejected.Length;
            foreach (var b in ejected.OrderBy(_ => rng.Next()))
            {
                ReplaceSomewhere(b);
            }

            return true;
        }

        /// <summary>Puts an ejected activity at a random free start, if there is one.</summary>
        private void ReplaceSomewhere(int b)
        {
            var starts = _i.Starts[b];
            if (starts.Length == 0)
            {
                return;
            }

            var offset = rng.Next(starts.Length);
            for (var k = 0; k < starts.Length; k++)
            {
                var s = starts[(offset + k) % starts.Length];
                if (TryPlace(b, s))
                {
                    return;
                }
            }
        }

        private bool TryPlace(int a, int s)
        {
            if (!schedule.IsFree(a, s) || schedule.FindRooms(a, s) is not { } rooms)
            {
                return false;
            }

            schedule.Place(a, s, rooms);
            return true;
        }
    }
}
