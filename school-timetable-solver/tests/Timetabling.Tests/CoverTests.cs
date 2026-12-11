using Timetabling.Domain;

namespace Timetabling.Tests;

public class HungarianTests
{
    [Theory]
    [InlineData(1, 3, 3)]
    [InlineData(2, 4, 6)]
    [InlineData(3, 5, 5)]
    [InlineData(4, 2, 7)]
    [InlineData(5, 6, 6)]
    public void MatchesBruteForceOnRandomMatrices(int seed, int rows, int columns)
    {
        var rng = new Random(seed);
        var cost = new int[rows, columns];
        for (var i = 0; i < rows; i++)
        {
            for (var j = 0; j < columns; j++)
            {
                cost[i, j] = rng.Next(0, 50);
            }
        }

        var assignment = Hungarian.Solve(cost);
        Assert.Equal(rows, assignment.Distinct().Count());
        Assert.Equal(Best(cost, 0, new bool[columns]), Enumerable.Range(0, rows).Sum(i => cost[i, assignment[i]]));
    }

    [Fact]
    public void RejectsMoreRowsThanColumns() => Assert.Throws<ArgumentException>(() => Hungarian.Solve(new int[3, 2]));

    private static int Best(int[,] cost, int row, bool[] used)
    {
        if (row == cost.GetLength(0))
        {
            return 0;
        }

        var best = int.MaxValue;
        for (var j = 0; j < cost.GetLength(1); j++)
        {
            if (used[j])
            {
                continue;
            }

            used[j] = true;
            best = Math.Min(best, cost[row, j] + Best(cost, row + 1, used));
            used[j] = false;
        }

        return best;
    }
}

public class CoverPlannerTests
{
    // One day of four periods. T1 teaches 7A P1-P2; T2 teaches 7B P1 and is free afterwards; T3 is free all day.
    private static readonly Week OneDay = new(1, 4, [], 1);

    private static (Problem Problem, Timetable Timetable) School(bool withSupervisor, int t3Free = 4)
    {
        var teachers = new List<Teacher>
        {
            new("T1", "Ms One", ["Maths"], 6, []),
            new("T2", "Mr Two", ["Maths"], 6, []),
            new("T3", "Ms Three", ["English"], 6, Enumerable.Range(t3Free, 4 - t3Free).ToList()),
        };
        if (withSupervisor)
        {
            teachers.Add(new Teacher("CS1", "Cover", [], 6, [], null, CoverSupervisor: true));
        }

        var problem = Tiny.Problem(
        [
            Tiny.Lesson("7A-m1", "Maths", "7A", "T1"),
            Tiny.Lesson("7A-m2", "Maths", "7A", "T1"),
            Tiny.Lesson("7B-m1", "Maths", "7B", "T2"),
        ], teachers, week: OneDay);
        var timetable = new Timetable(
        [
            new Placement("7A-m1", 0, ["R1"]),
            new Placement("7A-m2", 1, ["R1"]),
            new Placement("7B-m1", 0, ["R2"]),
        ], new CostBreakdown(0, 0, 0, 0, 0, 0, 0, 0));
        return (problem, timetable);
    }

    [Fact]
    public void CoverSupervisors_AreUsedFirst()
    {
        var (problem, timetable) = School(withSupervisor: true);
        var plan = CoverPlanner.Plan(problem, timetable, ["T1"], 0, new Dictionary<string, int>());
        Assert.All(plan.Assignments, a => Assert.Equal(CoverKind.Supervisor, a.Kind));
        Assert.Equal(2, plan.Cost);
    }

    [Fact]
    public void Teachers_CoverAtMostOnceADay_AndASpecialistIsPreferred()
    {
        var (problem, timetable) = School(withSupervisor: false);
        var plan = CoverPlanner.Plan(problem, timetable, ["T1"], 0, new Dictionary<string, int>());
        var p1 = plan.Assignments.Single(a => a.Start == 0);
        var p2 = plan.Assignments.Single(a => a.Start == 1);
        Assert.Equal("T3", p1.CoverId); // T2 is teaching at P1
        Assert.Equal("T2", p2.CoverId); // T3 already covered today; T2 is a Maths specialist anyway
        Assert.Equal(CoverKind.Specialist, p2.Kind);
    }

    [Fact]
    public void ProtectedPlanningTime_IsNeverUsed_SoSupplyIsBookedInstead()
    {
        // T3 is only in for P1-P2 and must keep two free periods, so cannot cover; T2 teaches at P1.
        var (problem, timetable) = School(withSupervisor: false, t3Free: 2);
        var plan = CoverPlanner.Plan(problem, timetable, ["T1"], 0, new Dictionary<string, int>());
        var p1 = plan.Assignments.Single(a => a.Start == 0);
        Assert.Equal(CoverKind.Supply, p1.Kind);
        Assert.Null(p1.CoverId);
        Assert.Equal(1, plan.SupplyNeeded);
    }

    [Fact]
    public void Fairness_SpreadsCoverToWhoeverHasDoneLeast()
    {
        var problem = Tiny.Problem(
            [Tiny.Lesson("7A-m1", "Maths", "7A", "T1")],
            [new Teacher("T1", "Ms One", ["Maths"], 6, []), new Teacher("T2", "Mr Two", ["English"], 6, []), new Teacher("T3", "Ms Three", ["English"], 6, [])],
            week: OneDay);
        var timetable = new Timetable([new Placement("7A-m1", 2, ["R1"])], new CostBreakdown(0, 0, 0, 0, 0, 0, 0, 0));
        var plan = CoverPlanner.Plan(problem, timetable, ["T1"], 0, new Dictionary<string, int> { ["T2"] = 5, ["T3"] = 1 });
        Assert.Equal("T3", plan.Assignments.Single().CoverId);
    }

    [Fact]
    public void OptionBlockAbsence_NeedsCoverOnlyForThatClass()
    {
        var problem = SchoolGenerator.Generate(42, 6);
        var timetable = Solver.Solve(problem, new SolverOptions { Iterations = 600_000 }).Timetable;
        var block = problem.Activities.First(a => a.Sessions.Count > 1);
        var absent = block.Sessions[2].TeacherId;
        var day = problem.Week.Day(timetable.Placements.Single(p => p.ActivityId == block.Id).Start);
        var plan = CoverPlanner.Plan(problem, timetable, [absent], day, new Dictionary<string, int>());
        var item = plan.Assignments.Single(a => a.ActivityId == block.Id);
        Assert.Equal(block.Sessions[2].Subject, item.Subject);
        Assert.Equal(absent, item.AbsentTeacherId);
    }

    [Fact]
    public void SupervisorCap_CountsPeriods_SoDoubleLessonsUseTwo()
    {
        var week = new Week(1, 4, [], 3);
        var problem = Tiny.Problem(
            [Tiny.Lesson("d1", "Maths", "7A", "T1", length: 2), Tiny.Lesson("d2", "Maths", "7A", "T1", length: 2)],
            [new Teacher("T1", "Ms One", ["Maths"], 6, []), new Teacher("CS1", "Cover", [], 6, [], null, CoverSupervisor: true)],
            week: week);
        var timetable = new Timetable([new Placement("d1", 0, ["R1"]), new Placement("d2", 2, ["R1"])], new CostBreakdown(0, 0, 0, 0, 0, 0, 0, 0));
        var plan = CoverPlanner.Plan(problem, timetable, ["T1"], 0, new Dictionary<string, int>(), new CoverRules(SupervisorDailyCap: 3));
        Assert.Equal("CS1", plan.Assignments[0].CoverId);
        Assert.Equal(CoverKind.Supply, plan.Assignments[1].Kind); // 2 + 2 periods would exceed the cap of 3
    }

    [Fact]
    public void UnknownTeacher_AndBadDay_AreRejected()
    {
        var (problem, timetable) = School(withSupervisor: true);
        Assert.Throws<ArgumentException>(() => CoverPlanner.Plan(problem, timetable, ["NOPE"], 0, new Dictionary<string, int>()));
        Assert.Throws<ArgumentOutOfRangeException>(() => CoverPlanner.Plan(problem, timetable, ["T1"], 3, new Dictionary<string, int>()));
    }
}
