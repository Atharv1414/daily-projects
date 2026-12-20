using StvCount.Application;
using StvCount.Domain;

namespace StvCount.Tests;

public class MarkReaderTests
{
    private static Reading Read(params string[] marks) => MarkReader.Read(new("P1", [.. marks]), marks.Length);

    [Fact]
    public void ACompletePaper_IsReadInOrder()
    {
        var clear = Assert.IsType<Reading.Clear>(Read("3", " 1 ", "2"));
        Papers.Same([1, 2, 0], clear.Ranking);
        Assert.False(clear.Truncated);
    }

    [Theory]
    [InlineData("AB", "1", "2", "4", "")]
    [InlineData("A", "1", "3", "", "")]
    [InlineData("AB", "1", "2", "3", "3")]
    public void ABrokenSequence_CountsUpToTheBreak(string expected, params string[] marks)
    {
        var clear = Assert.IsType<Reading.Clear>(Read(marks));
        Assert.Equal(expected, Papers.Letters(clear.Ranking));
        Assert.True(clear.Truncated);
    }

    [Theory]
    [InlineData(RejectionGround.UnmarkedOrUncertain, "", "", "")]
    [InlineData(RejectionGround.UnmarkedOrUncertain, "X", "", "")]
    [InlineData(RejectionGround.UnmarkedOrUncertain, "1", "0", "")]
    [InlineData(RejectionGround.NoFirstPreference, "2", "3", "")]
    [InlineData(RejectionGround.MoreThanOneFirstPreference, "1", "1", "2")]
    public void AnythingUnclear_GoesToPeopleWithAProposedGround(RejectionGround ground, params string[] marks) =>
        Assert.Equal(ground, Assert.IsType<Reading.Doubtful>(Read(marks)).ProposedGround);

    [Fact]
    public void UnsureScansMissingMarksAndHandwriting_AreDoubtful()
    {
        var paper = new ScannedPaper("P1", ["1", "2"]);
        Assert.IsType<Reading.Clear>(MarkReader.Read(paper with { Confidence = 0.90 }, 2));
        Assert.IsType<Reading.Doubtful>(MarkReader.Read(paper with { Confidence = 0.89 }, 2));
        Assert.Equal(
            RejectionGround.NoIdentifyingMark,
            Assert.IsType<Reading.Doubtful>(MarkReader.Read(paper with { HasIdentifyingMark = false }, 2)).ProposedGround);
        Assert.Equal(
            RejectionGround.VoterIdentifiable,
            Assert.IsType<Reading.Doubtful>(MarkReader.Read(paper with { WritingOutsideBoxes = true }, 2)).ProposedGround);
    }
}

public class BltFileTests
{
    [Fact]
    public void WhatIsWrittenIsReadBack()
    {
        var profile = Papers.Profile(3, "4:ABC", "2:C");
        var written = BltFile.Write(new("Pier", 2, [new(0, "Ann Orr", "Civic"), new(1, "Bo (Jr) Lee", "Labour"), new(2, "Cy", "Independent")], profile));
        var read = BltFile.Read(written);

        Assert.Equal(("Pier", 2), (read.Title, read.Seats));
        Assert.Equal(["Ann Orr", "Bo (Jr) Lee", "Cy"], read.Candidates.Select(c => c.Name));
        Assert.Equal(profile.Fingerprint(), read.Profile.Fingerprint());
    }

    [Fact]
    public void WithdrawnCandidatesAndCommentsAreSkipped()
    {
        var read = BltFile.Read("# test\n3 1\n-2\n5 2 1 0\n1 2 0\n0\n\"A\"\n\"B\"\n\"C\"\n\"T\"");
        Assert.Equal(5, read.Profile.ValidPapers);
        Papers.Same([0], read.Profile.Rankings.Single().Ranking);
    }

    [Theory]
    [InlineData("")]
    [InlineData("3 1\n5 1 2\n0")]
    [InlineData("3 1\n5 1 1 0\n0\n\"A\"\n\"B\"\n\"C\"")]
    [InlineData("3 1\n5 9 0\n0\n\"A\"\n\"B\"\n\"C\"")]
    [InlineData("3 1\nfive 1 0\n0")]
    public void DamagedFiles_AreRefusedWithAFormatError(string text) => Assert.Throws<FormatException>(() => BltFile.Read(text));
}
