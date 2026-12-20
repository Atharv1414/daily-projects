using StvCount.Domain;

namespace StvCount.Tests;

public class StatutoryCounterTests
{
    [Theory]
    [InlineData(100, 3, 26)]
    [InlineData(99, 3, 25)]
    [InlineData(5000, 4, 1001)]
    [InlineData(1, 1, 1)]
    public void Quota_IgnoresTheFractionThenAddsOne(int papers, int seats, int quota) =>
        Assert.Equal(quota, StatutoryCounter.Quota(papers, seats));

    [Fact]
    public void Surplus_MovesAtATruncatedFiveDecimalValue()
    {
        // 18 papers, 2 seats: quota 7. A has 10, surplus 3, so each paper moves at 0.30000.
        var record = StatutoryCounter.Count(Papers.Profile(4, "6:AB", "4:AC", "5:C", "3:D"), 2);

        Assert.Equal(7, record.Quota);
        var transfer = record.Stages[1];
        Assert.Equal(StageKind.SurplusTransfer, transfer.Kind);
        Assert.Equal(["7.00000", "1.80000", "6.20000", "3.00000"], transfer.Totals.Select(t => t.ToString()));
        Assert.Equal(VoteValue.Zero, transfer.LostToFractions);
    }

    [Fact]
    public void Surplus_ThatDoesNotDivideLosesTheRemainder()
    {
        // 16 papers, 2 seats: quota 6. A has 9, surplus 3: 3 / 9 is cut to 0.33333 and 0.00003 is lost.
        var record = StatutoryCounter.Count(Papers.Profile(4, "9:AB", "4:C", "3:D"), 2);

        Assert.Equal("2.99997", record.Stages[1].Totals[1].ToString());
        Assert.Equal("0.00003", record.Stages[1].LostToFractions.ToString());
    }

    [Fact]
    public void SecondTransfer_MultipliesTheValueAtWhichThePaperArrived()
    {
        // 23 papers, 3 seats: quota 6. A: 12 papers, surplus 6, value 0.5. B gets 4 + 12 x 0.5 = 10, surplus 4.
        // A's old papers then move at 4 x 0.5 / 10 = 0.2 and B's own first preferences at 4 x 1 / 10 = 0.4.
        var record = StatutoryCounter.Count(Papers.Profile(5, "12:ABC", "4:BD", "4:C", "2:D", "1:E"), 3);

        var second = record.Stages[2];
        Assert.Equal(1, second.Subject);
        Assert.Equal("6.40000", second.Totals[2].ToString());
        Assert.Equal("3.60000", second.Totals[3].ToString());
    }

    [Fact]
    public void VotesEqualToTheQuota_ElectWithoutATransfer()
    {
        var record = StatutoryCounter.Count(Papers.Profile(3, "4:AB", "3:B", "2:C"), 1 + 1);

        Assert.Equal(4, record.Quota);
        Assert.Contains(0, record.Stages[0].Elected);
        Assert.DoesNotContain(record.Stages, s => s.Kind == StageKind.SurplusTransfer);
    }

    [Fact]
    public void Transfers_SkipCandidatesAlreadyElectedOrExcluded()
    {
        // A and B both reach the quota at once, so A's surplus goes straight past B to C.
        var record = StatutoryCounter.Count(Papers.Profile(5, "10:ABC", "8:B", "2:C", "3:D", "1:E"), 3);

        Papers.Same([0, 1], record.Stages[0].Elected);
        Assert.Equal(0, record.Stages[1].Subject);
        Assert.Equal(VoteValue.FromVotes(8), record.Stages[1].Totals[1]);
        Assert.True(record.Stages[1].Totals[2] > VoteValue.FromVotes(2));
    }

    [Fact]
    public void Exclusion_MovesPapersAtTheValueTheyHold()
    {
        var record = StatutoryCounter.Count(Papers.Profile(5, "10:AB", "5:C", "4:D", "1:BC", "3:E"), 2);

        // Quota 8, A's surplus 2 at 0.2: B holds 1 + 2 = 3 level with E, who had more at stage 1. B goes.
        var exclusion = record.Stages[2];
        Assert.Equal((1, TieResolution.EarlierStage), (exclusion.Subject!.Value, exclusion.Tie));
        Assert.Equal("6.00000", exclusion.Totals[2].ToString());
        Assert.Equal("2.00000", exclusion.NonTransferable.ToString());
    }

    [Fact]
    public void LastVacancies_AreFilledWithoutAnotherTransfer()
    {
        var record = StatutoryCounter.Count(Papers.Profile(3, "5:A", "4:B", "3:CB"), 2);

        Assert.Equal([StageKind.FirstPreferences, StageKind.Exclusion, StageKind.LastVacancies], record.Stages.Select(s => s.Kind));
        Assert.Equal(0, record.Stages[1].PapersMoved);
        Assert.Equal("AB", Papers.Letters(record.Elected));
    }

    [Fact]
    public void LevelAtEveryStage_StopsForALotAndNeverGuesses()
    {
        var profile = Papers.Profile(4, "5:A", "2:BA", "2:CA", "4:D");
        var stopped = StatutoryCounter.Count(profile, 2);

        Assert.False(stopped.IsComplete);
        Assert.Equal(LotPurpose.Exclusion, stopped.Pending!.Purpose);
        Papers.Same([1, 2], stopped.Pending.Tied);

        var lot = new DrawnLot(stopped.Pending.Stage, LotPurpose.Exclusion, stopped.Pending.Tied, 2);
        var resumed = StatutoryCounter.Count(profile, 2, [lot]);
        Assert.Equal(2, resumed.Stages[1].Subject);
        Assert.Equal(TieResolution.Lot, resumed.Stages[1].Tie);
    }

    [Fact]
    public void ALotDrawnForAnotherTie_IsIgnored()
    {
        var profile = Papers.Profile(4, "5:A", "2:BA", "2:CA", "4:D");
        var wrongStage = new DrawnLot(9, LotPurpose.Exclusion, [1, 2], 2);
        var notInTheTie = new DrawnLot(2, LotPurpose.Exclusion, [1, 2], 3);

        Assert.False(StatutoryCounter.Count(profile, 2, [wrongStage, notInTheTie]).IsComplete);
    }

    [Fact]
    public void EqualSurpluses_NeedALotForTheOrder()
    {
        var stopped = StatutoryCounter.Count(Papers.Profile(5, "8:AC", "8:BD", "3:C", "3:D", "1:E"), 3);

        Assert.Equal(new(2, LotPurpose.SurplusOrder, stopped.Pending!.Tied), stopped.Pending);
        Papers.Same([0, 1], stopped.Pending.Tied);
    }

    [Fact]
    public void Uncontested_IsRefused() =>
        Assert.Throws<ArgumentException>(() => StatutoryCounter.Count(Papers.Profile(2, "1:A"), 2));
}

public class TieBreakerTests
{
    private static Stage Totals(int number, params int[] votes) => new(
        number, StageKind.Exclusion, null, TieResolution.NotTied, 0, [.. votes.Select(v => VoteValue.FromVotes(v))], default, default, []);

    [Fact]
    public void UsesTheMostRecentUnequalStageNotTheFirst()
    {
        Stage[] stages = [Totals(1, 5, 3), Totals(2, 4, 6), Totals(3, 7, 7)];

        Papers.Same([0], TieBreaker.LookBack(stages, [0, 1], LotPurpose.Exclusion));
        Papers.Same([1], TieBreaker.LookBack(stages, [0, 1], LotPurpose.SurplusOrder));
    }

    [Fact]
    public void ThreeWayTie_KeepsLookingBackWithTheOnesStillLevel()
    {
        Stage[] stages = [Totals(1, 2, 1, 9), Totals(2, 3, 3, 5), Totals(3, 6, 6, 6)];

        Papers.Same([1], TieBreaker.LookBack(stages, [0, 1, 2], LotPurpose.Exclusion));
    }
}

public class VoteValueTests
{
    [Fact]
    public void TransferValue_TruncatesAndNeverRounds() =>
        Assert.Equal(66_666, VoteValue.TransferValue(VoteValue.FromVotes(2), VoteValue.One, VoteValue.FromVotes(3)).Units);

    [Fact]
    public void TransferValue_SurvivesNumbersThatOverflow64Bits()
    {
        var total = VoteValue.FromVotes(50_000_000);
        Assert.Equal(50_000, VoteValue.TransferValue(VoteValue.FromVotes(25_000_000), VoteValue.One, total).Units);
    }
}
