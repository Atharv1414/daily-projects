using System.Collections.Immutable;
using System.Diagnostics;
using System.Globalization;
using StvCount.Application;
using StvCount.Domain;

namespace StvCount.Cli;

/// <summary>The analysis commands: method comparison, sensitivity to misreads, and speed.</summary>
internal static class Experiments
{
    /// <summary>Counts many synthetic wards three ways and reports how often the people elected differ.</summary>
    public static void Compare(TextWriter output, int elections, int voters)
    {
        var meekDiffers = 0;
        var firstsDiffer = 0;
        var looked = 0;
        var lots = 0;
        var spoiledProofs = 0;
        for (var seed = 1; seed <= elections; seed++)
        {
            var seats = 3 + (seed % 2);
            var (_, rankings) = new WardSimulator(seed).Ward(6 + (seed % 5), voters);
            var profile = Profile(6 + (seed % 5), rankings);
            var record = CountDrawingLots(profile, seats, ref lots);
            looked += record.Stages.Count(s => s.Tie == TieResolution.EarlierStage);
            spoiledProofs += CountVerifier.Check(profile, record).IsEmpty ? 0 : 1;
            var elected = record.Elected.ToHashSet();
            meekDiffers += elected.SetEquals(AlternativeCounts.Meek(profile, seats)) ? 0 : 1;
            firstsDiffer += elected.SetEquals(AlternativeCounts.MostFirstPreferences(profile, seats)) ? 0 : 1;
        }

        output.WriteLine(string.Create(CultureInfo.InvariantCulture, $"{elections:N0} synthetic wards of {voters:N0} voters, 6-10 candidates, 3-4 seats"));
        output.WriteLine(string.Create(CultureInfo.InvariantCulture, $"different people elected under Meek's method:       {meekDiffers,5} ({(double)meekDiffers / elections:P1})"));
        output.WriteLine(string.Create(CultureInfo.InvariantCulture, $"different people elected on first preferences only: {firstsDiffer,5} ({(double)firstsDiffer / elections:P1})"));
        output.WriteLine($"ties settled by an earlier stage: {looked}, lots drawn: {lots}");
        output.WriteLine($"counts that failed the independent check: {spoiledProofs}");
    }

    /// <summary>Misreads a share of papers many times over and reports how often the result would change.</summary>
    public static void Sensitivity(TextWriter output, int wards, int trials, int voters)
    {
        output.WriteLine(string.Create(CultureInfo.InvariantCulture, $"{wards} wards of {voters:N0} voters, {trials} rescans each"));
        output.WriteLine("papers misread   results changed   wards that ever changed");
        double[] rates = [0.0005, 0.001, 0.005, 0.01, 0.05];
        foreach (var rate in rates)
        {
            var changed = 0;
            var fragile = 0;
            var lots = 0;
            for (var seed = 1; seed <= wards; seed++)
            {
                var (_, rankings) = new WardSimulator(seed).Ward(8, voters);
                var truth = CountDrawingLots(Profile(8, rankings), 4, ref lots).Elected.ToHashSet();
                var flips = Enumerable.Range(0, trials).Count(t =>
                {
                    var draws = 0;
                    var misread = new WardSimulator((seed * 10_007) + t).Misread(rankings, rate);
                    return !truth.SetEquals(CountDrawingLots(Profile(8, misread), 4, ref draws).Elected);
                });
                changed += flips;
                fragile += flips > 0 ? 1 : 0;
            }

            output.WriteLine(string.Create(
                CultureInfo.InvariantCulture, $"{rate,13:P2}   {(double)changed / (wards * trials),15:P2}   {fragile,10} of {wards}"));
        }
    }

    public static void Bench(TextWriter output)
    {
        output.WriteLine("   papers   distinct rankings   merge       count       verify");
        int[] sizes = [10_000, 100_000, 500_000];
        foreach (var voters in sizes)
        {
            var (_, rankings) = new WardSimulator(7).Ward(10, voters);
            var clock = Stopwatch.StartNew();
            var profile = Profile(10, rankings);
            var merged = clock.Elapsed;
            var lots = 0;
            CountDrawingLots(profile, 4, ref lots);
            const int repeats = 20;
            clock.Restart();
            CountRecord record = null!;
            for (var i = 0; i < repeats; i++)
            {
                record = CountDrawingLots(profile, 4, ref lots);
            }

            var counted = clock.Elapsed / repeats;
            clock.Restart();
            var problems = CountVerifier.Check(profile, record);
            output.WriteLine(string.Create(
                CultureInfo.InvariantCulture,
                $"{voters,9:N0}   {profile.Rankings.Length,17:N0}   {merged.TotalMilliseconds,5:N0} ms   {counted.TotalMilliseconds,7:N2} ms   {clock.ElapsedMilliseconds,5:N0} ms   {(problems.IsEmpty ? "agrees" : problems[0])}"));
        }
    }

    /// <summary>Simulations have no returning officer, so the first tied candidate stands in for the draw.</summary>
    internal static CountRecord CountDrawingLots(BallotProfile profile, int seats, ref int lots)
    {
        var drawn = new List<DrawnLot>();
        var record = StatutoryCounter.Count(profile, seats, drawn);
        while (record.Pending is { } pending)
        {
            lots++;
            drawn.Add(new(pending.Stage, pending.Purpose, pending.Tied, pending.Tied[0]));
            record = StatutoryCounter.Count(profile, seats, drawn);
        }

        return record;
    }

    internal static BallotProfile Profile(int candidates, IEnumerable<ImmutableArray<int>> rankings) =>
        BallotProfile.Create(candidates, rankings.Select(r => new RankedPapers(r, 1)));
}
