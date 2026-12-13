using AdDecisioning.Domain;

namespace AdDecisioning.Tests;

public class PolicyTests
{
    [Theory]
    [InlineData(5, 29, false)]
    [InlineData(5, 30, true)]
    [InlineData(20, 59, true)]
    [InlineData(21, 0, false)]
    [InlineData(23, 45, false)]
    public void HfssWatershed_RunsFrom0530To2100UkTime_InWinter(int hour, int minute, bool banned)
    {
        var at = new DateTimeOffset(2026, 12, 10, hour, minute, 0, TimeSpan.Zero);
        Assert.Equal(banned, Policy.InHfssWatershed(at));
    }

    [Fact]
    public void HfssWatershed_UsesBritishSummerTime_NotUtc()
    {
        // 20:30 UTC in July is 21:30 BST: after the watershed, so allowed.
        Assert.False(Policy.InHfssWatershed(new DateTimeOffset(2026, 7, 1, 20, 30, 0, TimeSpan.Zero)));

        // 19:59 UTC in July is 20:59 BST: still inside it.
        Assert.True(Policy.InHfssWatershed(new DateTimeOffset(2026, 7, 1, 19, 59, 0, TimeSpan.Zero)));
    }

    [Theory]
    [InlineData(AdCategory.Alcohol, AgeRating.PG, false, Rejection.ProtectedAudience)]
    [InlineData(AdCategory.Gambling, AgeRating.U, false, Rejection.ProtectedAudience)]
    [InlineData(AdCategory.Gambling, AgeRating.Fifteen, true, Rejection.ProtectedAudience)]
    [InlineData(AdCategory.HfssFood, AgeRating.Fifteen, false, null)]
    [InlineData(AdCategory.Alcohol, AgeRating.Twelve, false, null)]
    [InlineData(AdCategory.Retail, AgeRating.U, true, null)]
    public void ProtectedCategories_StayAwayFromChildrensAndUOrPgContent(AdCategory category, AgeRating rating, bool kids, Rejection? expected)
    {
        var line = Build.Line("l1", category: category);
        Assert.Equal(expected, Policy.Check(line, Build.Request(at: Times.Late, rating: rating, kids: kids)));
    }

    [Fact]
    public void Targeting_IsCheckedInOrderAndRegionsIgnoreCase()
    {
        var line = Build.Line("l1", targeting: new Targeting(Regions: ["scotland"], Devices: [Device.Mobile]));
        Assert.Equal(Rejection.Region, Policy.Check(line, Build.Request(region: "Wales")));
        Assert.Equal(Rejection.Device, Policy.Check(line, Build.Request(region: "Scotland")));
        Assert.Null(Policy.Check(line, Build.Request(region: "Scotland", device: Device.Mobile)));
    }

    [Theory]
    [InlineData(17, 2, 23, true)]
    [InlineData(17, 2, 1, true)]
    [InlineData(17, 2, 3, false)]
    [InlineData(9, 17, 16, true)]
    [InlineData(9, 17, 17, false)]
    public void Daypart_WrapsMidnight(int start, int end, int hour, bool inside)
    {
        var at = new DateTimeOffset(2026, 12, 10, hour, 0, 0, TimeSpan.Zero);
        Assert.Equal(inside, Policy.InDaypart(new Targeting(StartHour: start, EndHour: end), at));
    }

    [Fact]
    public void Flight_IsHalfOpen()
    {
        var line = Build.Line("l1");
        Assert.Equal(Rejection.OutsideFlight, Policy.Check(line, Build.Request(at: Build.End)));
        Assert.Null(Policy.Check(line, Build.Request(at: Build.Start)));
    }

    [Fact]
    public void Auditor_CatchesABreakTheEngineShouldNeverBuild()
    {
        var lines = new[] { Build.Line("a", category: AdCategory.Alcohol, advertiser: "X"), Build.Line("b", category: AdCategory.Alcohol, advertiser: "X") }
            .ToDictionary(l => l.Id);
        var request = Build.Request(rating: AgeRating.PG, pod: 30);
        var bad = new Decision("d", "r1", [new PlacedAd(1, "a", "X", "a-30", 30, Tier.Standard, 1), new PlacedAd(2, "b", "X", "b-30", 30, Tier.Standard, 1)], 30, 60, []);
        var problems = PolicyAuditor.Audit(request, bad, lines);
        Assert.Contains(problems, p => p.Contains("two Alcohol", StringComparison.Ordinal));
        Assert.Contains(problems, p => p.Contains("appears twice", StringComparison.Ordinal));
        Assert.Contains(problems, p => p.Contains("children", StringComparison.Ordinal));
        Assert.Contains(problems, p => p.Contains("60s placed in a 30s break", StringComparison.Ordinal));
    }
}
