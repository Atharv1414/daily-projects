using StvCount.Application;
using StvCount.Domain;

namespace StvCount.Tests;

/// <summary>Facts that must hold for every election, tried on many generated ones.</summary>
public class CountPropertyTests
{
    public static TheoryData<int> Seeds => [.. Enumerable.Range(1, 40)];

    private static (BallotProfile Profile, int Seats) Election(int seed)
    {
        // Small electorates on odd seeds: ties and exact quotas are common there and rare in real wards.
        var candidates = 3 + (seed % 8);
        var voters = seed % 2 == 1 ? 8 + seed : 2_000;
        var (_, rankings) = new WardSimulator(seed).Ward(candidates, voters);
        return (BallotProfile.Create(candidates, rankings.Select(r => new RankedPapers(r, 1))), 1 + (seed % Math.Min(5, candidates - 1)));
    }

    [Theory]
    [MemberData(nameof(Seeds))]
    public void TheIndependentCheckAgreesAndEverySeatIsFilled(int seed)
    {
        var (profile, seats) = Election(seed);
        var elected = Papers.WithLots(profile, seats, out var record);

        Assert.Empty(CountVerifier.Check(profile, record));
        Assert.Equal(seats, elected.Distinct().Count());
        Assert.True(record.Stages.Length <= (2 * profile.CandidateCount) + 1);
    }

    [Theory]
    [MemberData(nameof(Seeds))]
    public void ASolidCoalitionGetsTheSeatsItsQuotasAreWorth(int seed)
    {
        // Voters who put the same group of candidates on top, in any order, elect at least one of them per full quota.
        var random = new Random(seed);
        const int coalitionSize = 3;
        var coalition = random.Next(20, 80);
        var papers = Enumerable.Range(0, 100).Select(v =>
        {
            int[] inside = [0, 1, 2];
            int[] outside = [3, 4, 5, 6];
            random.Shuffle(inside);
            random.Shuffle(outside);
            return new RankedPapers(v < coalition ? [.. inside, .. outside] : [.. outside, .. inside], 1);
        });
        var profile = BallotProfile.Create(7, papers);

        var elected = Papers.WithLots(profile, 4, out var record);

        // One vote is allowed for what truncation removes over the whole count.
        var deserved = Math.Min(coalitionSize, (coalition - 1) / record.Quota);
        Assert.True(elected.Count(c => c < coalitionSize) >= deserved);
    }

    [Fact]
    public void TheOrderThePapersWereScannedInDoesNotMatter()
    {
        var (_, rankings) = new WardSimulator(5).Ward(7, 500);
        var forwards = BallotProfile.Create(7, rankings.Select(r => new RankedPapers(r, 1)));
        rankings.Reverse();
        var backwards = BallotProfile.Create(7, rankings.Select(r => new RankedPapers(r, 1)));

        Assert.Equal(forwards.Fingerprint(), backwards.Fingerprint());
        Papers.WithLots(forwards, 3, out var a);
        Papers.WithLots(backwards, 3, out var b);
        Assert.Equal(a.Stages.Select(s => s.Totals.ToArray()), b.Stages.Select(s => s.Totals.ToArray()));
    }
}

/// <summary>A check that cannot fail proves nothing, so each test here hands it a doctored record.</summary>
public class CountVerifierTests
{
    private readonly BallotProfile _profile = Papers.Profile(5, "12:ABC", "4:BD", "4:C", "2:D", "1:E");

    private CountRecord Honest()
    {
        Papers.WithLots(_profile, 3, out var record);
        Assert.Empty(CountVerifier.Check(_profile, record));
        return record;
    }

    private static CountRecord Change(CountRecord record, int stage, Func<Stage, Stage> edit) =>
        record with { Stages = record.Stages.SetItem(stage, edit(record.Stages[stage])) };

    [Fact]
    public void CatchesAVoteMovedBetweenCandidates()
    {
        var doctored = Change(Honest(), 1, s => s with
        {
            Totals = s.Totals.SetItem(2, s.Totals[2] + VoteValue.One).SetItem(3, s.Totals[3] - VoteValue.One),
        });
        Assert.Contains(CountVerifier.Check(_profile, doctored), p => p.StartsWith("Stage 2: candidate 2", StringComparison.Ordinal));
    }

    [Fact]
    public void CatchesOneHundredThousandthOfAVote()
    {
        var doctored = Change(Honest(), 2, s => s with { LostToFractions = new(s.LostToFractions.Units + 1) });
        Assert.NotEmpty(CountVerifier.Check(_profile, doctored));
    }

    [Fact]
    public void CatchesTheWrongCandidateBeingMoved()
    {
        var doctored = Change(Honest(), 1, s => s with { Subject = 3 });
        Assert.Contains(CountVerifier.Check(_profile, doctored), p => p.Contains("not the largest", StringComparison.Ordinal));
    }

    [Fact]
    public void CatchesADifferentWinner()
    {
        var honest = Honest();
        Assert.NotEmpty(CountVerifier.Check(_profile, honest with { Elected = honest.Elected.SetItem(2, 4) }));
    }

    [Fact]
    public void CatchesAMisstatedQuota() => Assert.NotEmpty(CountVerifier.Check(_profile, Honest() with { Quota = 7 }));

    [Fact]
    public void CatchesATieThatWasNotExplained()
    {
        var profile = Papers.Profile(4, "5:A", "2:BA", "2:CA", "4:D");
        Papers.WithLots(profile, 2, out var record);
        var hidden = Change(record, 1, s => s with { Tie = TieResolution.NotTied });
        Assert.Contains(CountVerifier.Check(profile, hidden), p => p.Contains("how the tie was settled", StringComparison.Ordinal));
    }
}

public class AlternativeCountsTests
{
    [Fact]
    public void Meek_PassesVotesOnThroughCandidatesAlreadyElected()
    {
        var profile = Papers.Profile(4, "60:AB", "20:C", "15:D", "5:BC");
        Papers.Same([0, 1], AlternativeCounts.Meek(profile, 2).Order());
    }

    [Fact]
    public void Meek_WithOneSeatIsTheAlternativeVote()
    {
        var profile = Papers.Profile(3, "40:A", "35:BC", "25:CB");
        Papers.Same([1], AlternativeCounts.Meek(profile, 1));
        Papers.Same([0], AlternativeCounts.MostFirstPreferences(profile, 1));
    }
}
