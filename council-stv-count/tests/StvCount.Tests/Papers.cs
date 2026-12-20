using System.Collections.Immutable;
using StvCount.Domain;

namespace StvCount.Tests;

/// <summary>Short notation for tests: "4:ABC" is four papers ranking A, then B, then C.</summary>
internal static class Papers
{
    public static BallotProfile Profile(int candidates, params string[] lines) => BallotProfile.Create(candidates, lines.Select(Parse));

    public static ImmutableArray<int> Ranking(string letters) => [.. letters.Select(c => c - 'A')];

    public static string Letters(IEnumerable<int> candidates) => string.Concat(candidates.Select(c => (char)('A' + c)));

    public static ImmutableArray<int> WithLots(BallotProfile profile, int seats, out CountRecord record)
    {
        var lots = new List<DrawnLot>();
        record = StatutoryCounter.Count(profile, seats, lots);
        while (record.Pending is { } p)
        {
            lots.Add(new(p.Stage, p.Purpose, p.Tied, p.Tied[^1]));
            record = StatutoryCounter.Count(profile, seats, lots);
        }

        return record.Elected;
    }

    /// <summary>Compares element by element: ImmutableArray's own equality is by reference.</summary>
    public static void Same(IEnumerable<int> expected, IEnumerable<int> actual) => Assert.Equal(expected.ToArray(), actual.ToArray());

    private static RankedPapers Parse(string line)
    {
        var parts = line.Split(':');
        return new(Ranking(parts[1]), int.Parse(parts[0], System.Globalization.CultureInfo.InvariantCulture));
    }
}
