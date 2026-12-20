using System.Globalization;
using StvCount.Domain;

namespace StvCount.Cli;

/// <summary>Prints a count stage by stage: who moved, what moved and where everybody stands.</summary>
internal static class Table
{
    public static void Print(TextWriter output, string title, IReadOnlyList<Candidate> candidates, CountRecord record)
    {
        output.WriteLine(title);
        output.WriteLine(string.Create(
            CultureInfo.InvariantCulture, $"{record.ValidPapers:N0} valid papers, {record.Seats} seats, quota {record.Quota:N0}"));
        output.WriteLine();
        var previous = new VoteValue[candidates.Count];
        foreach (var stage in record.Stages)
        {
            output.WriteLine($"Stage {stage.Number}: {Describe(stage, candidates)}");
            foreach (var candidate in candidates.OrderByDescending(c => stage.Totals[c.Position].Units))
            {
                var now = stage.Totals[candidate.Position];
                var change = now - previous[candidate.Position];
                if (now == VoteValue.Zero && change == VoteValue.Zero)
                {
                    continue;
                }

                var sign = change > VoteValue.Zero ? "+" : string.Empty;
                var note = stage.Elected.Contains(candidate.Position) ? "  ELECTED" : string.Empty;
                output.WriteLine($"  {candidate.Name,-12}{candidate.Party,-17}{now,14}{(change == VoteValue.Zero ? string.Empty : sign + change),16}{note}");
                previous[candidate.Position] = now;
            }

            output.WriteLine($"  {"not transferable",-29}{stage.NonTransferable,14}   lost to fractions {stage.LostToFractions}");
            output.WriteLine();
        }

        output.WriteLine(record.Pending is { } lot
            ? $"STOPPED: draw a lot between {string.Join(", ", lot.Tied.Select(c => candidates[c].Name))} ({lot.Purpose})."
            : $"Elected: {string.Join(", ", record.Elected.Select(c => candidates[c].Name))}");
    }

    private static string Describe(Stage stage, IReadOnlyList<Candidate> candidates)
    {
        var name = stage.Subject is { } s ? candidates[s].Name : string.Empty;
        var papers = string.Create(CultureInfo.InvariantCulture, $"{stage.PapersMoved:N0} papers");
        var tie = stage.Tie == TieResolution.NotTied ? string.Empty : $", tie settled by {(stage.Tie == TieResolution.Lot ? "lot" : "earlier stage")}";
        return stage.Kind switch
        {
            StageKind.FirstPreferences => "first preferences",
            StageKind.SurplusTransfer => $"surplus of {name}, {papers}{tie}",
            StageKind.Exclusion => $"{name} excluded, {papers}{tie}",
            _ => "last vacancies filled",
        };
    }
}
