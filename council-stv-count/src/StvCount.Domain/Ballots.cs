using System.Collections.Immutable;
using System.Globalization;
using System.Security.Cryptography;
using System.Text;

namespace StvCount.Domain;

/// <summary>A candidate. <paramref name="Position"/> is the zero-based order on the ballot paper.</summary>
public sealed record Candidate(int Position, string Name, string Party);

/// <summary>Identical ballot papers: one ranking and the number of papers that carry it.</summary>
public sealed record RankedPapers(ImmutableArray<int> Ranking, int Papers);

/// <summary>
/// Every valid paper of a contest, with identical rankings merged. All papers with one ranking
/// always sit in the same pile at the same value under this counting method, so merging them
/// changes the speed of a count and nothing else.
/// </summary>
public sealed class BallotProfile
{
    private BallotProfile(int candidateCount, ImmutableArray<RankedPapers> rankings)
    {
        CandidateCount = candidateCount;
        Rankings = rankings;
        ValidPapers = rankings.Sum(r => r.Papers);
    }

    public int CandidateCount { get; }

    public ImmutableArray<RankedPapers> Rankings { get; }

    public int ValidPapers { get; }

    public static BallotProfile Create(int candidateCount, IEnumerable<RankedPapers> papers)
    {
        ArgumentNullException.ThrowIfNull(papers);
        ArgumentOutOfRangeException.ThrowIfLessThan(candidateCount, 1);
        var merged = new Dictionary<string, (ImmutableArray<int> Ranking, int Papers)>(StringComparer.Ordinal);
        foreach (var (ranking, count) in papers)
        {
            Validate(candidateCount, ranking, count);
            var key = Key(ranking);
            merged[key] = merged.TryGetValue(key, out var seen)
                ? (ranking, checked(seen.Papers + count))
                : (ranking, count);
        }

        // A canonical order makes the fingerprint independent of the order the papers were scanned in.
        return new(
            candidateCount,
            [.. merged.OrderBy(p => p.Key, StringComparer.Ordinal).Select(p => new RankedPapers(p.Value.Ranking, p.Value.Papers))]);
    }

    /// <summary>SHA-256 over the canonical profile. Two counts of the same papers share it.</summary>
    public string Fingerprint()
    {
        var text = new StringBuilder().Append(CultureInfo.InvariantCulture, $"candidates={CandidateCount}\n");
        foreach (var (ranking, papers) in Rankings)
        {
            text.Append(CultureInfo.InvariantCulture, $"{papers}:{Key(ranking)}\n");
        }

        return Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(text.ToString())));
    }

    private static string Key(ImmutableArray<int> ranking) => string.Join(',', ranking);

    private static void Validate(int candidateCount, ImmutableArray<int> ranking, int papers)
    {
        if (papers < 1)
        {
            throw new ArgumentException($"A ranking needs at least one paper, got {papers}.", nameof(papers));
        }

        if (ranking.IsDefaultOrEmpty)
        {
            throw new ArgumentException("A valid paper has at least a first preference.", nameof(ranking));
        }

        if (ranking.Any(c => c < 0 || c >= candidateCount) || ranking.Distinct().Count() != ranking.Length)
        {
            throw new ArgumentException($"Ranking [{Key(ranking)}] repeats or names an unknown candidate.", nameof(ranking));
        }
    }
}
