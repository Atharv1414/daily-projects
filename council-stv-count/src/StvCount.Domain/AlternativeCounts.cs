using System.Collections.Immutable;

namespace StvCount.Domain;

/// <summary>Other ways to fill the same seats from the same papers. For comparison, never for a declaration.</summary>
public static class AlternativeCounts
{
    private const double Tolerance = 1e-7;
    private const int MaximumIterations = 10_000;

    /// <summary>The most first preferences win: what the ward would get with one vote each.</summary>
    public static ImmutableArray<int> MostFirstPreferences(BallotProfile profile, int seats)
    {
        ArgumentNullException.ThrowIfNull(profile);
        var totals = new long[profile.CandidateCount];
        foreach (var (ranking, papers) in profile.Rankings)
        {
            totals[ranking[0]] += papers;
        }

        return [.. Enumerable.Range(0, totals.Length).OrderByDescending(c => totals[c]).ThenBy(c => c).Take(seats)];
    }

    /// <summary>
    /// Meek's method: elected candidates keep a fraction of every vote that reaches them, including
    /// votes passed on later, and the quota falls as papers run out. It needs a computer, which is
    /// why the statute uses something a counting hall could do by hand.
    /// </summary>
    public static ImmutableArray<int> Meek(BallotProfile profile, int seats)
    {
        ArgumentNullException.ThrowIfNull(profile);
        var keep = Enumerable.Repeat(1.0, profile.CandidateCount).ToArray();
        var elected = new List<int>();
        var hopeful = Enumerable.Range(0, profile.CandidateCount).ToHashSet();

        while (elected.Count < seats && elected.Count + hopeful.Count > seats)
        {
            var votes = Converge(profile, seats, keep, elected, hopeful);
            if (elected.Count >= seats || elected.Count + hopeful.Count <= seats)
            {
                break;
            }

            var lowest = hopeful.OrderBy(c => votes[c]).ThenByDescending(c => c).First();
            hopeful.Remove(lowest);
            keep[lowest] = 0;
        }

        elected.AddRange(hopeful.Order().Take(seats - elected.Count));
        return [.. elected];
    }

    private static double[] Converge(BallotProfile profile, int seats, double[] keep, List<int> elected, HashSet<int> hopeful)
    {
        var votes = new double[keep.Length];
        for (var iteration = 0; iteration < MaximumIterations; iteration++)
        {
            Array.Clear(votes);
            var excess = 0.0;
            foreach (var (ranking, papers) in profile.Rankings)
            {
                double left = papers;
                foreach (var candidate in ranking)
                {
                    var kept = left * keep[candidate];
                    votes[candidate] += kept;
                    left -= kept;
                    if (left <= 0)
                    {
                        break;
                    }
                }

                excess += left;
            }

            var quota = (profile.ValidPapers - excess) / (seats + 1);
            var reached = hopeful.Where(c => votes[c] > quota + Tolerance).OrderByDescending(c => votes[c]).ThenBy(c => c).ToArray();
            foreach (var candidate in reached.Take(seats - elected.Count))
            {
                hopeful.Remove(candidate);
                elected.Add(candidate);
            }

            var surplus = elected.Sum(c => Math.Max(0, votes[c] - quota));
            if (elected.Count >= seats || surplus < Tolerance * profile.ValidPapers)
            {
                break;
            }

            foreach (var candidate in elected)
            {
                keep[candidate] = Math.Min(1.0, keep[candidate] * quota / votes[candidate]);
            }
        }

        return votes;
    }
}
