using System.Text.RegularExpressions;

namespace Redline.Core.Review;

public enum IssueKind
{
    BrokenReference,
    DuplicateClause,
    DuplicateDefinition,
    UnusedDefinition,
    LostDefinition,
}

public sealed record ContractIssue(IssueKind Kind, string Subject, string Message);

/// <summary>
/// Finds the knock-on damage of a change that reads fine on its own: a reference to a clause that
/// went, or a defined term that is still used after its definition was struck out.
/// </summary>
public static partial class ContractChecks
{
    public static IReadOnlyList<ContractIssue> Check(string text)
    {
        var outline = Outline.Of(text);
        var issues = new List<ContractIssue>();

        foreach (var group in outline.Clauses.GroupBy(c => c).Where(g => g.Count() > 1))
        {
            issues.Add(new(IssueKind.DuplicateClause, group.Key, $"Clause {group.Key} appears {group.Count()} times."));
        }

        foreach (var reference in outline.References.Distinct().Where(r => !outline.Clauses.Contains(r)))
        {
            issues.Add(new(IssueKind.BrokenReference, reference, $"The text refers to clause {reference}, which does not exist."));
        }

        foreach (var group in outline.Definitions.GroupBy(d => d))
        {
            if (group.Count() > 1)
            {
                issues.Add(new(IssueKind.DuplicateDefinition, group.Key, $"\"{group.Key}\" is defined {group.Count()} times."));
            }

            // One mention per definition is the definition itself.
            if (Mentions(text, group.Key) <= group.Count())
            {
                issues.Add(new(IssueKind.UnusedDefinition, group.Key, $"\"{group.Key}\" is defined but never used."));
            }
        }

        return issues;
    }

    /// <summary>Only the issues that accepting every open change would introduce.</summary>
    public static IReadOnlyList<ContractIssue> Introduced(string agreed, string proposed)
    {
        var known = Check(agreed).Select(i => (i.Kind, i.Subject)).ToHashSet();
        var issues = Check(proposed).Where(i => !known.Contains((i.Kind, i.Subject))).ToList();
        var defined = Outline.Of(proposed).Definitions;
        foreach (var term in Outline.Of(agreed).Definitions.Distinct().Except(defined))
        {
            var uses = Mentions(proposed, term);
            if (uses > 0)
            {
                issues.Add(new(
                    IssueKind.LostDefinition, term, $"\"{term}\" is still used ({uses} {(uses == 1 ? "place" : "places")}) but its definition would go."));
            }
        }

        return issues;
    }

    private static int Mentions(string text, string term) =>
        Regex.Count(text, $@"\b{Regex.Escape(term)}s?\b", RegexOptions.None, TimeSpan.FromSeconds(2));

    private sealed record Outline(List<string> Clauses, List<string> References, List<string> Definitions)
    {
        public static Outline Of(string text) => new(
            [.. ClauseNumber().Matches(text).Select(m => m.Groups[1].Value)],
            [.. ClauseReference().Matches(text).SelectMany(m => NumberPattern().Matches(m.Value).Select(n => n.Value))],
            [.. Definition().Matches(text).Select(m => m.Groups[1].Value)]);
    }

    [GeneratedRegex(@"^\s*(\d+(?:\.\d+)*)\.?[ \t]+\S", RegexOptions.Multiline, 2000)]
    private static partial Regex ClauseNumber();

    [GeneratedRegex(@"\b[Cc]lauses?\s+\d+(?:\.\d+)*(?:(?:\s*,\s*|\s+and\s+|\s+or\s+|\s+to\s+)\d+(?:\.\d+)*)*", RegexOptions.None, 2000)]
    private static partial Regex ClauseReference();

    [GeneratedRegex(@"\d+(?:\.\d+)*", RegexOptions.None, 2000)]
    private static partial Regex NumberPattern();

    [GeneratedRegex("[\"“]([A-Z][A-Za-z ]{1,60})[\"”]\\s+means\\b", RegexOptions.None, 2000)]
    private static partial Regex Definition();
}
