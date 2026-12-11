using Timetabling.Domain;

namespace Timetabling.Tests;

public class WeekTests
{
    [Theory]
    [InlineData(0, 1, true)]
    [InlineData(0, 2, true)] // P1-P2, no break between them
    [InlineData(1, 2, false)] // P2-P3 crosses morning break
    [InlineData(3, 2, false)] // P4-P5 crosses lunch
    [InlineData(4, 2, true)] // P5-P6
    [InlineData(5, 2, false)] // P6 into the next day
    [InlineData(29, 1, true)]
    [InlineData(30, 1, false)]
    [InlineData(-1, 1, false)]
    public void CanStart_RespectsBreaksLunchAndDayEnds(int start, int length, bool expected) =>
        Assert.Equal(expected, Week.SixPeriodDay.CanStart(start, length));

    [Fact]
    public void Afternoon_AndLabels_FollowTheDayShape()
    {
        var week = Week.SixPeriodDay;
        Assert.False(week.IsAfternoon(3));
        Assert.True(week.IsAfternoon(4));
        Assert.Equal("Tue P1", week.Label(6));
        Assert.Equal("Fri P6", week.Label(29));
    }
}

public class ProblemValidatorTests
{
    [Fact]
    public void GeneratedSchool_IsValid() => Assert.Empty(ProblemValidator.Validate(SchoolGenerator.Generate(7, 4)));

    [Fact]
    public void UnknownReferences_AndUnqualifiedTeachers_AreReported()
    {
        var problem = Tiny.Problem(
        [
            Tiny.Lesson("a1", "Maths", "7Z", "T1"),
            Tiny.Lesson("a2", "Science", "7A", "T1", kind: RoomKind.Science),
            Tiny.Lesson("a3", "Maths", "7A", "NOBODY"),
        ]);
        var errors = ProblemValidator.Validate(problem);
        Assert.Contains(errors, e => e.Contains("unknown group 7Z", StringComparison.Ordinal));
        Assert.Contains(errors, e => e.Contains("T1 is not qualified to teach Science", StringComparison.Ordinal));
        Assert.Contains(errors, e => e.Contains("unknown teacher NOBODY", StringComparison.Ordinal));
    }

    [Fact]
    public void CountingBounds_CatchAnOverfullGroup()
    {
        var lessons = Enumerable.Range(0, 7).Select(k => Tiny.Lesson($"m{k}", "Maths", "7A", k % 2 == 0 ? "T1" : "T2")).ToList();
        var errors = ProblemValidator.Validate(Tiny.Problem(lessons));
        Assert.Contains(errors, e => e.Contains("group 7A: 7 periods of lessons do not fit in a 6-period week", StringComparison.Ordinal));
    }

    [Fact]
    public void RoomTooSmall_AndDuplicateIds_AreReported()
    {
        var problem = Tiny.Problem([Tiny.Lesson("a", "Maths", "7A", "T1", size: 45), Tiny.Lesson("a", "Maths", "7B", "T2")]);
        var errors = ProblemValidator.Validate(problem);
        Assert.Contains(errors, e => e.Contains("duplicate activity id a", StringComparison.Ordinal));
        Assert.Contains(errors, e => e.Contains("no General room holds 45 students", StringComparison.Ordinal));
    }

    [Fact]
    public void CoverSupervisors_CannotBeTimetabled()
    {
        var teachers = new[] { new Teacher("CS1", "Cover", ["Maths"], 6, [], null, CoverSupervisor: true) };
        var errors = ProblemValidator.Validate(Tiny.Problem([Tiny.Lesson("a", "Maths", "7A", "CS1")], teachers));
        Assert.Contains(errors, e => e.Contains("cover supervisor", StringComparison.Ordinal));
    }

    [Fact]
    public void Solver_RefusesAnInvalidProblem() =>
        Assert.Throws<ProblemException>(() => Solver.Solve(Tiny.Problem([Tiny.Lesson("a", "Maths", "7A", "NOBODY")])));
}
