using System.Collections.Immutable;
using System.Globalization;

namespace StvCount.Domain;

/// <summary>The grounds in rule 44(1)(a) to (e) on which a ballot paper is void.</summary>
public enum RejectionGround
{
    NoIdentifyingMark,
    NoFirstPreference,
    MoreThanOneFirstPreference,
    VoterIdentifiable,
    UnmarkedOrUncertain,
}

/// <summary>What the scanner saw: one text per candidate box, and how sure it was of the worst one.</summary>
public sealed record ScannedPaper(
    string PaperNumber,
    ImmutableArray<string> Marks,
    double Confidence = 1.0,
    bool HasIdentifyingMark = true,
    bool WritingOutsideBoxes = false);

/// <summary>The machine's reading of a paper: either clear enough to count, or a question for people.</summary>
public abstract record Reading
{
    private Reading()
    {
    }

    /// <summary>Countable without a person. <paramref name="Truncated"/> is set when the sequence broke.</summary>
    public sealed record Clear(ImmutableArray<int> Ranking, bool Truncated) : Reading;

    /// <summary>The machine never rejects a paper. It proposes a ground and people decide.</summary>
    public sealed record Doubtful(RejectionGround ProposedGround, string Reason) : Reading;
}

/// <summary>Turns scanned marks into a ranking, or into a doubtful paper for adjudication.</summary>
public static class MarkReader
{
    public const double MinimumConfidence = 0.90;

    public static Reading Read(ScannedPaper paper, int candidateCount)
    {
        ArgumentNullException.ThrowIfNull(paper);
        if (paper.Marks.Length != candidateCount)
        {
            throw new ArgumentException(
                $"Paper {paper.PaperNumber} has {paper.Marks.Length} boxes, the contest has {candidateCount} candidates.",
                nameof(paper));
        }

        if (!paper.HasIdentifyingMark)
        {
            return new Reading.Doubtful(RejectionGround.NoIdentifyingMark, "Unique identifying mark could not be read.");
        }

        if (paper.WritingOutsideBoxes)
        {
            return new Reading.Doubtful(RejectionGround.VoterIdentifiable, "Writing outside the boxes may identify the voter.");
        }

        var marks = paper.Marks.Select(m => m.Trim()).ToArray();
        if (marks.All(m => m.Length == 0))
        {
            return new Reading.Doubtful(RejectionGround.UnmarkedOrUncertain, "Paper is unmarked.");
        }

        if (paper.Confidence < MinimumConfidence)
        {
            return new Reading.Doubtful(
                RejectionGround.UnmarkedOrUncertain,
                string.Create(CultureInfo.InvariantCulture, $"Scanner confidence {paper.Confidence:0.00} is below {MinimumConfidence:0.00}."));
        }

        var numbers = new int[marks.Length];
        for (var i = 0; i < marks.Length; i++)
        {
            if (marks[i].Length > 0 && !TryReadNumber(marks[i], out numbers[i]))
            {
                // Rule 44(2): a cross or a word is not void if the intention is clear. That is a judgement.
                return new Reading.Doubtful(RejectionGround.UnmarkedOrUncertain, $"Box {i + 1} holds '{marks[i]}', which is not a number.");
            }
        }

        return numbers.Count(n => n == 1) switch
        {
            0 => new Reading.Doubtful(RejectionGround.NoFirstPreference, "No box is marked 1."),
            > 1 => new Reading.Doubtful(RejectionGround.MoreThanOneFirstPreference, "More than one box is marked 1."),
            _ => Sequence(numbers),
        };
    }

    /// <summary>Takes preferences 1, 2, 3… and stops at the first number that is missing or repeated.</summary>
    private static Reading.Clear Sequence(int[] numbers)
    {
        var ranking = ImmutableArray.CreateBuilder<int>();
        for (var next = 1; numbers.Count(n => n == next) == 1; next++)
        {
            ranking.Add(Array.IndexOf(numbers, next));
        }

        return new Reading.Clear(ranking.ToImmutable(), Truncated: numbers.Count(n => n > 0) > ranking.Count);
    }

    private static bool TryReadNumber(string mark, out int number) =>
        int.TryParse(mark, NumberStyles.None, CultureInfo.InvariantCulture, out number) && number > 0;
}
