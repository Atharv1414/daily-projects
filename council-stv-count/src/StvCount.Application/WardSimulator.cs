using System.Collections.Immutable;
using System.Globalization;
using StvCount.Domain;

namespace StvCount.Application;

/// <summary>
/// Makes synthetic wards. Voters have a party, rank their own party's candidates first (with a pull
/// towards whoever is printed higher on the paper), then move to nearby parties, and many stop early.
/// </summary>
public sealed class WardSimulator(int seed)
{
    private static readonly (string Name, double Share, double Place)[] Parties =
    [
        ("Civic Alliance", 0.31, 0.35),
        ("Labour & Trades", 0.24, 0.20),
        ("Unionist Forum", 0.20, 0.90),
        ("Liberal Reform", 0.12, 0.60),
        ("Green Future", 0.08, 0.10),
        ("Independent", 0.05, 0.50),
    ];

    private static readonly string[] Surnames =
    [
        "Abernethy", "Baillie", "Carnegie", "Drummond", "Erskine", "Farquhar", "Galbraith", "Haldane",
        "Innes", "Jardine", "Kinnaird", "Lorimer", "Menzies", "Napier", "Ogilvie", "Pringle",
    ];

    private readonly Random _random = new(seed);

    public (ImmutableArray<Candidate> Candidates, List<ImmutableArray<int>> Rankings) Ward(int candidateCount, int voters)
    {
        ArgumentOutOfRangeException.ThrowIfLessThan(candidateCount, 2);
        ArgumentOutOfRangeException.ThrowIfGreaterThan(candidateCount, Surnames.Length);

        // The larger parties stand a second candidate once every party has one.
        var parties = Enumerable.Range(0, candidateCount).Select(i => i % Parties.Length).OrderBy(_ => _random.Next()).ToArray();
        ImmutableArray<Candidate> candidates = [.. parties.Select((p, i) => new Candidate(i, Surnames[i], Parties[p].Name))];
        var appeal = parties.Select(_ => (_random.NextDouble() - 0.5) * 0.3).ToArray();
        var swing = Parties.Select(p => p.Share * (0.6 + (0.8 * _random.NextDouble()))).ToArray();
        var rankings = new List<ImmutableArray<int>>(voters);
        for (var v = 0; v < voters; v++)
        {
            rankings.Add(Vote(parties, appeal, swing));
        }

        return (candidates, rankings);
    }

    /// <summary>Turns rankings into scanned papers, with the mistakes real papers have.</summary>
    public IEnumerable<ScannedPaper> Scan(IReadOnlyList<ImmutableArray<int>> rankings, int candidateCount, double mistakeRate)
    {
        ArgumentNullException.ThrowIfNull(rankings);
        for (var i = 0; i < rankings.Count; i++)
        {
            var marks = Enumerable.Repeat(string.Empty, candidateCount).ToArray();
            for (var p = 0; p < rankings[i].Length; p++)
            {
                marks[rankings[i][p]] = (p + 1).ToString(CultureInfo.InvariantCulture);
            }

            var paper = new ScannedPaper(string.Create(CultureInfo.InvariantCulture, $"P{i + 1:000000}"), [.. marks]);
            yield return _random.NextDouble() < mistakeRate ? Spoil(paper, rankings[i]) : paper;
        }
    }

    /// <summary>Swaps two neighbouring preferences on a share of the papers: a typical misread.</summary>
    public IEnumerable<ImmutableArray<int>> Misread(IEnumerable<ImmutableArray<int>> rankings, double rate)
    {
        ArgumentNullException.ThrowIfNull(rankings);
        foreach (var ranking in rankings)
        {
            if (ranking.Length < 2 || _random.NextDouble() >= rate)
            {
                yield return ranking;
                continue;
            }

            var at = _random.Next(ranking.Length - 1);
            yield return ranking.SetItem(at, ranking[at + 1]).SetItem(at + 1, ranking[at]);
        }
    }

    private ImmutableArray<int> Vote(int[] parties, double[] appeal, double[] swing)
    {
        var home = Pick(swing);
        var utilities = new double[parties.Length];
        for (var c = 0; c < parties.Length; c++)
        {
            var distance = Math.Abs(Parties[parties[c]].Place - Parties[home].Place);
            var loyalty = parties[c] == home ? 2.0 : 0.0;
            var printedHigher = -0.04 * c;
            utilities[c] = loyalty - (1.5 * distance) + appeal[c] + printedHigher + (0.45 * _random.NextDouble());
        }

        var length = 1;
        while (length < parties.Length && _random.NextDouble() < 0.68)
        {
            length++;
        }

        return [.. Enumerable.Range(0, parties.Length).OrderByDescending(c => utilities[c]).Take(length)];
    }

    private int Pick(double[] weights)
    {
        var target = _random.NextDouble() * weights.Sum();
        for (var i = 0; i < weights.Length - 1; i++)
        {
            target -= weights[i];
            if (target < 0)
            {
                return i;
            }
        }

        return weights.Length - 1;
    }

    private ScannedPaper Spoil(ScannedPaper paper, ImmutableArray<int> ranking)
    {
        var first = ranking[0];
        var other = (first + 1) % paper.Marks.Length;
        return _random.Next(6) switch
        {
            0 => paper with { Marks = [.. paper.Marks.Select(_ => string.Empty)] },
            1 => paper with { Marks = paper.Marks.SetItem(first, "1").SetItem(other, "1") },
            2 => paper with { Marks = [.. paper.Marks.Select((_, i) => i == first ? "X" : string.Empty)] },
            3 => paper with { Marks = paper.Marks.SetItem(first, string.Empty) },
            4 => paper with { Confidence = 0.6 },
            _ => paper with { WritingOutsideBoxes = true },
        };
    }
}
