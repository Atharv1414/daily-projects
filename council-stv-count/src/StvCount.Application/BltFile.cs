using System.Collections.Immutable;
using System.Globalization;
using System.Text;
using StvCount.Domain;

namespace StvCount.Application;

public sealed record BltElection(string Title, int Seats, ImmutableArray<Candidate> Candidates, BallotProfile Profile);

/// <summary>
/// Reads and writes the .blt format that STV programs exchange: a header with candidates and seats,
/// one "papers rankings… 0" line per ranking, a closing 0, then the names and the title in quotes.
/// </summary>
public static class BltFile
{
    public static BltElection Read(string text)
    {
        ArgumentNullException.ThrowIfNull(text);
        var lines = text.Split('\n').Select(l => l.Trim()).Where(l => l.Length > 0 && l[0] != '#').ToArray();
        var line = 0;
        var header = Numbers(Next());
        if (header.Length != 2 || header[0] < 2 || header[1] < 1)
        {
            throw new FormatException("The first line must hold the number of candidates and the number of seats.");
        }

        var (count, seats) = (header[0], header[1]);
        var papers = new List<RankedPapers>();
        var withdrawn = new HashSet<int>();
        for (var numbers = Numbers(Next()); numbers[0] != 0; numbers = Numbers(Next()))
        {
            if (numbers[0] < 0)
            {
                withdrawn.UnionWith(numbers.Select(n => -n - 1));
                continue;
            }

            if (numbers.Length < 3 || numbers[^1] != 0)
            {
                throw new FormatException($"Line {line} must be a number of papers, at least one preference and a closing 0.");
            }

            ImmutableArray<int> ranking = [.. numbers[1..^1].Select(n => n - 1).Where(c => !withdrawn.Contains(c))];
            if (ranking.Length > 0)
            {
                papers.Add(new(ranking, numbers[0]));
            }
        }

        var candidates = Enumerable.Range(0, count).Select(i => ParseCandidate(i, Unquote(Next()))).ToImmutableArray();
        var title = line < lines.Length ? Unquote(Next()) : "Untitled";
        try
        {
            return new(title, seats, candidates, BallotProfile.Create(count, papers));
        }
        catch (ArgumentException e)
        {
            throw new FormatException(e.Message, e);
        }

        string Next() => line < lines.Length ? lines[line++] : throw new FormatException("The file ends too early.");
    }

    public static string Write(BltElection election)
    {
        ArgumentNullException.ThrowIfNull(election);
        var text = new StringBuilder();
        text.Append(CultureInfo.InvariantCulture, $"{election.Candidates.Length} {election.Seats}\n");
        foreach (var (ranking, papers) in election.Profile.Rankings)
        {
            text.Append(CultureInfo.InvariantCulture, $"{papers} {string.Join(' ', ranking.Select(c => c + 1))} 0\n");
        }

        text.Append("0\n");
        foreach (var candidate in election.Candidates)
        {
            text.Append(CultureInfo.InvariantCulture, $"\"{candidate.Name} ({candidate.Party})\"\n");
        }

        return text.Append(CultureInfo.InvariantCulture, $"\"{election.Title}\"\n").ToString();
    }

    private static Candidate ParseCandidate(int position, string text)
    {
        var open = text.LastIndexOf(" (", StringComparison.Ordinal);
        return open > 0 && text[^1] == ')'
            ? new(position, text[..open], text[(open + 2)..^1])
            : new(position, text, "Independent");
    }

    private static string Unquote(string line) => line.Trim('"');

    private static int[] Numbers(string line)
    {
        var parts = line.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        var numbers = new int[parts.Length];
        for (var i = 0; i < parts.Length; i++)
        {
            if (!int.TryParse(parts[i], NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out numbers[i]))
            {
                throw new FormatException($"'{parts[i]}' is not a number.");
            }
        }

        return numbers;
    }
}
