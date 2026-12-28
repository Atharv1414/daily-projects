using Quayside.Raft;
using Quayside.Simulation;

namespace Quayside.Tests;

public class HistoryCheckerTests
{
    private static Operation Op(OperationKind kind, int slot, int? answer, long called, long returned, int target = -1) =>
        new(kind, slot, target, called) { Answer = answer, Returned = answer is null ? long.MaxValue : returned };

    [Fact]
    public void ViewAfterABooking_MustShowIt()
    {
        Operation book = Op(OperationKind.Book, 0, 1, 1, 2);
        Assert.True(HistoryChecker.IsExplained([book, Op(OperationKind.View, 0, 1, 3, 4)], 1));
        Assert.False(HistoryChecker.IsExplained([book, Op(OperationKind.View, 0, 0, 3, 4)], 1));
    }

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    public void ViewDuringABooking_MayShowEither(int seen) =>
        Assert.True(HistoryChecker.IsExplained([Op(OperationKind.Book, 0, 1, 1, 9), Op(OperationKind.View, 0, seen, 3, 4)], 1));

    [Fact]
    public void ViewsThatGoBackInTime_AreNotExplained() =>
        Assert.False(HistoryChecker.IsExplained(
            [Op(OperationKind.Book, 0, 1, 1, 9), Op(OperationKind.View, 0, 1, 2, 3), Op(OperationKind.View, 0, 0, 4, 5)], 1));

    [Fact]
    public void TwoBookingsForOnePlace_AreNotExplained() =>
        Assert.False(HistoryChecker.IsExplained([Op(OperationKind.Book, 0, 1, 1, 5), Op(OperationKind.Book, 0, 1, 2, 6)], 1));

    [Theory]
    [InlineData(0)]
    [InlineData(1)]
    public void UnansweredBooking_MayOrMayNotHaveHappened(int seen) =>
        Assert.True(HistoryChecker.IsExplained([Op(OperationKind.Book, 0, null, 1, 0), Op(OperationKind.View, 0, seen, 5, 6)], 1));

    [Fact]
    public void Move_FreesOnePlaceAndTakesAnother() =>
        Assert.True(HistoryChecker.IsExplained(
            [
                Op(OperationKind.Book, 0, 1, 1, 2),
                Op(OperationKind.Move, 1, 1, 3, 4, target: 0),
                Op(OperationKind.View, 0, 0, 5, 6),
                Op(OperationKind.View, 1, 1, 7, 8),
                Op(OperationKind.Cancel, 1, 1, 9, 10, target: 0),
                Op(OperationKind.View, 1, 0, 11, 12),
            ],
            1));
}

public class SimulationTests
{
    [Fact]
    public void RealCode_KeepsItsPromisesInFifteenHundredRuns()
    {
        SurveyResult survey = Hunt.Survey(1_500, firstSeed: 1_000_000);
        Assert.Empty(survey.Failures.Select(f => $"{f.Seed}: {f.Finding}"));
        Assert.True(survey.Totals.Crashes > 1_500 && survey.Totals.Snapshots > 1_500);

        // If clients gave up often there would be little left to check.
        Assert.True(survey.Totals.Unanswered < survey.Operations / 20);
    }

    [Fact]
    public void SameSeed_GivesTheSameRun()
    {
        RunResult first = World.Run(77);
        RunResult second = World.Run(77);
        Assert.Equal(first.Counts, second.Counts);
        Assert.Equal(first.History, second.History);
    }

    /// <summary>A check that never fails proves nothing, so each kind of mistake has to be noticed.</summary>
    [Theory]
    [InlineData(PlantedBug.VotesForShorterLogs, 200)]
    [InlineData(PlantedBug.ReadsWithoutAsking, 200)]
    [InlineData(PlantedBug.CutsLogOnEveryAppend, 1)]
    [InlineData(PlantedBug.AnswersBeforeSaving, 200)]
    [InlineData(PlantedBug.IgnoresRepeatedRequests, 200)]
    [InlineData(PlantedBug.SnapshotLosesRequestKeys, 200)]
    [InlineData(PlantedBug.ForgetsItsVote, 6_000)]
    public void PlantedMistake_IsFound(PlantedBug bug, int runs) => Assert.NotNull(Hunt.Find(bug, runs).First);
}
