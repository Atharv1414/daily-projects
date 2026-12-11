using Timetabling.Domain;

namespace Timetabling.Tests;

public class ScheduleTests
{
    /// <summary>Random place/unplace moves, half committed and half rolled back: the incremental total must always
    /// equal a full re-score, and the independent checker must agree with it.</summary>
    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(3)]
    public void IncrementalCost_MatchesFullRescore_AndTheChecker(int seed)
    {
        var problem = SchoolGenerator.Generate(seed, 3);
        var instance = new Instance(problem);
        var schedule = new Schedule(instance);
        var rng = new Random(seed);
        Solver.Construct(schedule, rng, null);
        Assert.Equal(schedule.Rescore(), schedule.Total);

        for (var step = 0; step < 3_000; step++)
        {
            var a = rng.Next(instance.ActivityCount);
            var s = instance.Starts[a][rng.Next(instance.Starts[a].Length)];
            schedule.BeginMove();
            schedule.Unplace(a);
            if (schedule.IsFree(a, s) && schedule.FindRooms(a, s) is { } rooms)
            {
                schedule.Place(a, s, rooms);
            }

            var predicted = schedule.Total + schedule.Delta();
            if (rng.Next(2) == 0)
            {
                schedule.Commit();
                Assert.Equal(predicted, schedule.Total);
            }
            else
            {
                schedule.Rollback();
            }

            if (step % 500 == 0)
            {
                Assert.Equal(schedule.Rescore(), schedule.Total);
            }
        }

        Assert.Equal(schedule.Rescore(), schedule.Total);
        var starts = schedule.SnapshotStarts();
        var placements = Enumerable.Range(0, instance.ActivityCount)
            .Select(a => new Placement(instance.ActivityIds[a], starts[a], starts[a] < 0 ? [] : [.. schedule.RoomsOf(a).Select(r => instance.RoomIds[r])]))
            .ToList();
        var check = TimetableChecker.Check(problem, placements);
        Assert.Empty(check.Violations);
        Assert.Equal(schedule.Total, check.Cost.Total);
        Assert.Equal(schedule.Unplaced, check.UnplacedCount);
    }

    [Fact]
    public void Rollback_RestoresTheExactState()
    {
        var problem = SchoolGenerator.Generate(5, 2);
        var schedule = new Schedule(new Instance(problem));
        Solver.Construct(schedule, new Random(5), null);
        var before = schedule.SnapshotStarts();
        var total = schedule.Total;

        schedule.BeginMove();
        for (var a = 0; a < 40; a++)
        {
            schedule.Unplace(a);
        }

        schedule.Rollback();
        Assert.Equal(before, schedule.SnapshotStarts());
        Assert.Equal(total, schedule.Total);
        Assert.Equal(total, schedule.Rescore());
    }

    [Fact]
    public void Moves_MustBeOpenedFirst()
    {
        var schedule = new Schedule(new Instance(Tiny.Problem([Tiny.Lesson("a", "Maths", "7A", "T1")])));
        Assert.Throws<InvalidOperationException>(() => schedule.Unplace(0));
        schedule.BeginMove();
        Assert.Throws<InvalidOperationException>(schedule.BeginMove);
    }
}

public class SolverTests
{
    [Fact]
    public void DemoSchool_IsFullyPlaced_WithNoClashes_AndAnnealingBeatsGreedy()
    {
        var problem = SchoolGenerator.Generate(42, 6);
        var greedy = Solver.Solve(problem, new SolverOptions { Iterations = 0 });
        var annealed = Solver.Solve(problem, new SolverOptions { Iterations = 1_500_000 });

        Assert.True(greedy.Stats.Unplaced > 0, "the greedy baseline should leave lessons unplaced on a full timetable");
        Assert.Equal(0, annealed.Stats.Unplaced);
        var check = TimetableChecker.Check(problem, annealed.Timetable.Placements);
        Assert.Empty(check.Violations);
        Assert.Equal(annealed.Timetable.Cost, check.Cost);
        Assert.True(annealed.Timetable.Cost.Total < greedy.Timetable.Cost.Total / 10);
    }

    [Fact]
    public void SameSeed_GivesTheSameTimetable()
    {
        var problem = SchoolGenerator.Generate(3, 2);
        var options = new SolverOptions { Seed = 9, Iterations = 50_000 };
        var first = Solver.Solve(problem, options).Timetable.Placements;
        var second = Solver.Solve(problem, options).Timetable.Placements;
        Assert.Equal(first.Select(p => (p.ActivityId, p.Start, string.Join(',', p.Rooms))), second.Select(p => (p.ActivityId, p.Start, string.Join(',', p.Rooms))));
    }

    [Fact]
    public void PinnedActivities_StayWherePinned()
    {
        var problem = Tiny.Problem(
        [
            Tiny.Lesson("assembly", "English", "7A", "T1", pinned: 0),
            Tiny.Lesson("m1", "Maths", "7A", "T2"),
            Tiny.Lesson("m2", "Maths", "7A", "T2"),
        ]);
        var result = Solver.Solve(problem, new SolverOptions { Iterations = 5_000 });
        Assert.Equal(0, result.Timetable.Placements.Single(p => p.ActivityId == "assembly").Start);
    }

    [Fact]
    public void RoomKinds_AndCapacities_AreRespected()
    {
        var problem = Tiny.Problem(
        [
            Tiny.Lesson("s1", "Science", "7A", "T2", kind: RoomKind.Science),
            Tiny.Lesson("m1", "Maths", "7B", "T1", size: 30),
        ]);
        var result = Solver.Solve(problem, new SolverOptions { Iterations = 1_000 });
        Assert.Equal("LAB", result.Timetable.Placements.Single(p => p.ActivityId == "s1").Rooms[0]);
        Assert.StartsWith("R", result.Timetable.Placements.Single(p => p.ActivityId == "m1").Rooms[0], StringComparison.Ordinal);
    }

    /// <summary>Exhaustive search over every combination of starts proves the annealer finds the true optimum on small cases.</summary>
    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(3)]
    [InlineData(4)]
    public void SmallProblems_ReachTheBruteForceOptimum(int seed)
    {
        var rng = new Random(seed);
        var subjects = new[] { "Maths", "English" };
        var activities = new List<Activity>();
        foreach (var group in new[] { "7A", "7B" })
        {
            for (var k = 0; k < 4; k++)
            {
                var subject = subjects[rng.Next(2)];
                activities.Add(Tiny.Lesson($"{group}-{k}", subject, group, rng.Next(2) == 0 ? "T1" : "T2", morning: subject == "Maths"));
            }
        }

        var problem = Tiny.Problem(activities);
        var optimum = BruteForce(new Instance(problem));
        var solved = Solver.Solve(problem, new SolverOptions { Seed = seed, Iterations = 60_000 });
        Assert.Equal(optimum, solved.Timetable.Cost.Total);
    }

    [Fact]
    public void MinimalPerturbation_MovesFarFewerLessonsThanSolvingAgain()
    {
        var problem = SchoolGenerator.Generate(11, 4);
        var original = Solver.Solve(problem, new SolverOptions { Seed = 11, Iterations = 800_000 });
        Assert.Equal(0, original.Stats.Unplaced);

        // A teacher drops Friday afternoons. Those lessons must move; ideally nothing much else does.
        var teacher = problem.Teachers.First(t => !t.CoverSupervisor && t.Unavailable.Count == 0 && t.Id.StartsWith("MAT", StringComparison.Ordinal));
        var friday = new List<int> { 28, 29 };
        var changed = problem with { Teachers = [.. problem.Teachers.Select(t => t.Id == teacher.Id ? t with { Unavailable = friday } : t)] };

        var repaired = Solver.Solve(changed, new SolverOptions { Seed = 11, Iterations = 800_000 }, original.Timetable.Placements);
        var fresh = Solver.Solve(changed, new SolverOptions { Seed = 12, Iterations = 800_000 });
        var movedRepair = TimetableViews.Diff(original.Timetable, repaired.Timetable).Count;
        var movedFresh = TimetableViews.Diff(original.Timetable, fresh.Timetable).Count;

        Assert.Equal(0, repaired.Stats.Unplaced);
        Assert.Empty(TimetableChecker.Check(changed, repaired.Timetable.Placements).Violations);
        Assert.True(movedRepair * 4 < movedFresh, $"repair moved {movedRepair}, fresh solve moved {movedFresh}");
        Assert.Equal(movedRepair, repaired.Stats.Moved);
    }

    [Fact]
    public void Cancellation_StopsTheSearch_AndStillReturnsAValidTimetable()
    {
        var problem = SchoolGenerator.Generate(2, 3);
        using var cts = new CancellationTokenSource();
        cts.Cancel();
        var result = Solver.Solve(problem, new SolverOptions { Iterations = 10_000_000 }, cancellationToken: cts.Token);
        Assert.True(result.Stats.Cancelled);
        Assert.True(result.Stats.Iterations < 10_000_000);
        Assert.Empty(TimetableChecker.Check(problem, result.Timetable.Placements).Violations);
    }

    [Fact]
    public void Progress_IsReported()
    {
        var reports = new List<SolveProgress>();
        Solver.Solve(SchoolGenerator.Generate(2, 2), new SolverOptions { Iterations = 40_000, ProgressEvery = 10_000 }, progress: new SyncProgress(reports));
        Assert.Equal(4, reports.Count);
        Assert.True(reports[^1].BestCost <= reports[0].BestCost);
    }

    private sealed class SyncProgress(List<SolveProgress> into) : IProgress<SolveProgress>
    {
        public void Report(SolveProgress value) => into.Add(value);
    }

    private static int BruteForce(Instance instance)
    {
        var schedule = new Schedule(instance);
        var best = int.MaxValue;
        void Recurse(int a)
        {
            if (a == instance.ActivityCount)
            {
                best = Math.Min(best, schedule.Total);
                return;
            }

            foreach (var s in instance.Starts[a])
            {
                if (!schedule.IsFree(a, s))
                {
                    continue;
                }

                // Every single-session lesson in these cases; try every room that fits, since rooms change the cost.
                foreach (var room in instance.RoomsOfKind[(int)instance.Kinds[a][0]])
                {
                    if (instance.RoomCapacity[room] < instance.Sizes[a][0] || !schedule.RoomAvailable(room, a, s))
                    {
                        continue;
                    }

                    schedule.BeginMove();
                    schedule.Place(a, s, [room]);
                    schedule.Commit();
                    Recurse(a + 1);
                    schedule.BeginMove();
                    schedule.Unplace(a);
                    schedule.Commit();
                }
            }
        }

        Recurse(0);
        return best;
    }
}
