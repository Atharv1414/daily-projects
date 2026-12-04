using System.Text;

namespace Screening.Domain;

public enum CopOutcome
{
    /// <summary>The name given matches the account holder.</summary>
    Match,

    /// <summary>Nearly right (a typo, an initial, a missing middle name): the payer is shown the real name.</summary>
    CloseMatch,

    /// <summary>Name matches but the payer said personal and it is a business account, or the other way round.</summary>
    AccountTypeMismatch,

    /// <summary>The names do not match.</summary>
    NoMatch,

    /// <summary>The receiving bank holds no such account.</summary>
    AccountNotFound,
}

public sealed record CopResult(CopOutcome Outcome, double Similarity, string? ActualName)
{
    /// <summary>Only a close match reveals the account holder's name, as in the UK scheme; a no-match must not leak it.</summary>
    public string? NameToShow => Outcome is CopOutcome.CloseMatch or CopOutcome.AccountTypeMismatch ? ActualName : null;
}

/// <summary>
/// Confirmation of Payee style name matching. Names are normalised (case, punctuation, titles, company suffixes),
/// then compared as token sets, by initials, and finally by Jaro-Winkler similarity to catch typos.
/// </summary>
public static class PayeeNameMatcher
{
    public const double CloseThreshold = 0.90;

    private static readonly HashSet<string> Titles = new(StringComparer.Ordinal)
    {
        "MR", "MRS", "MS", "MISS", "MX", "DR", "PROF", "SIR", "DAME", "REV", "LORD", "LADY",
    };

    private static readonly Dictionary<string, string> Suffixes = new(StringComparer.Ordinal)
    {
        ["LIMITED"] = "LTD",
        ["PLC"] = "PLC",
        ["LLP"] = "LLP",
        ["COMPANY"] = "CO",
        ["AND"] = "&",
        ["T/A"] = "TA",
        ["TRADING"] = "TA",
    };

    private static readonly HashSet<string> LegalForms = new(StringComparer.Ordinal) { "LTD", "PLC", "LLP", "CO" };

    public static CopResult Check(string givenName, AccountKind givenKind, string? holderName, AccountKind holderKind)
    {
        ArgumentNullException.ThrowIfNull(givenName);
        if (holderName is null)
        {
            return new CopResult(CopOutcome.AccountNotFound, 0, null);
        }

        var given = Tokens(givenName, holderKind == AccountKind.Business);
        var holder = Tokens(holderName, holderKind == AccountKind.Business);
        if (given.Count == 0)
        {
            return new CopResult(CopOutcome.NoMatch, 0, holderName);
        }

        var similarity = Similarity(given, holder);
        var outcome = Classify(given, holder, similarity);
        if (outcome is CopOutcome.Match or CopOutcome.CloseMatch && givenKind != holderKind)
        {
            outcome = CopOutcome.AccountTypeMismatch;
        }

        return new CopResult(outcome, Math.Round(similarity, 4), holderName);
    }

    /// <summary>Upper-cases, strips accents and punctuation, drops titles, and folds company suffixes to one spelling.</summary>
    public static IReadOnlyList<string> Tokens(string name, bool business = false)
    {
        ArgumentNullException.ThrowIfNull(name);
        var folded = new StringBuilder(name.Length);
        foreach (var c in name.Normalize(NormalizationForm.FormD))
        {
            if (char.GetUnicodeCategory(c) == System.Globalization.UnicodeCategory.NonSpacingMark)
            {
                continue;
            }

            folded.Append(c switch
            {
                '&' => " & ",
                '.' or ',' or '\'' or '’' => ' ',
                '-' => ' ',
                _ when char.IsLetterOrDigit(c) || c == '/' => char.ToUpperInvariant(c),
                _ => ' ',
            });
        }

        var tokens = new List<string>();
        foreach (var raw in folded.ToString().Split(' ', StringSplitOptions.RemoveEmptyEntries))
        {
            if (Titles.Contains(raw))
            {
                continue;
            }

            tokens.Add(Suffixes.TryGetValue(raw, out var canonical) ? canonical : raw);
        }

        // "Acme Ltd" and "Acme" are the same business to a payer; legal form alone should not cause a mismatch.
        if (business && tokens.Count > 1)
        {
            tokens.RemoveAll(LegalForms.Contains);
        }

        return tokens;
    }

    private static CopOutcome Classify(IReadOnlyList<string> given, IReadOnlyList<string> holder, double similarity)
    {
        if (given.SequenceEqual(holder) || SameSet(given, holder))
        {
            return CopOutcome.Match;
        }

        if (InitialsAgree(given, holder) || MissingMiddleName(given, holder) || similarity >= CloseThreshold)
        {
            return CopOutcome.CloseMatch;
        }

        return CopOutcome.NoMatch;
    }

    private static bool SameSet(IReadOnlyList<string> a, IReadOnlyList<string> b) =>
        a.Count == b.Count && a.OrderBy(t => t, StringComparer.Ordinal).SequenceEqual(b.OrderBy(t => t, StringComparer.Ordinal));

    /// <summary>"J SMITH" for "JOHN SMITH": same surname, and every given forename is an initial of the holder's.</summary>
    private static bool InitialsAgree(IReadOnlyList<string> given, IReadOnlyList<string> holder)
    {
        if (given.Count < 2 || holder.Count < 2 || given[^1] != holder[^1])
        {
            return false;
        }

        var givenFore = given.Take(given.Count - 1).ToList();
        var holderFore = holder.Take(holder.Count - 1).ToList();
        if (givenFore.Count > holderFore.Count)
        {
            return false;
        }

        return givenFore.Select((t, i) => t.Length == 1 ? holderFore[i][0] == t[0] : holderFore[i] == t).All(x => x);
    }

    /// <summary>"JOHN SMITH" for "JOHN PAUL SMITH": first and last names agree and the holder has extra middle names.</summary>
    private static bool MissingMiddleName(IReadOnlyList<string> given, IReadOnlyList<string> holder) =>
        given.Count >= 2 && holder.Count > given.Count && given[0] == holder[0] && given[^1] == holder[^1];

    private static double Similarity(IReadOnlyList<string> given, IReadOnlyList<string> holder)
    {
        var straight = JaroWinkler(string.Join(' ', given), string.Join(' ', holder));
        var sorted = JaroWinkler(
            string.Join(' ', given.OrderBy(t => t, StringComparer.Ordinal)),
            string.Join(' ', holder.OrderBy(t => t, StringComparer.Ordinal)));
        return Math.Max(straight, sorted);
    }

    /// <summary>Jaro-Winkler similarity in [0, 1], with the standard 0.1 prefix scale over up to four characters.</summary>
    public static double JaroWinkler(string a, string b)
    {
        ArgumentNullException.ThrowIfNull(a);
        ArgumentNullException.ThrowIfNull(b);
        if (a.Length == 0 && b.Length == 0)
        {
            return 1;
        }

        if (a.Length == 0 || b.Length == 0)
        {
            return 0;
        }

        var window = Math.Max(0, (Math.Max(a.Length, b.Length) / 2) - 1);
        var aMatched = new bool[a.Length];
        var bMatched = new bool[b.Length];
        var matches = 0;
        for (var i = 0; i < a.Length; i++)
        {
            var from = Math.Max(0, i - window);
            var to = Math.Min(b.Length - 1, i + window);
            for (var j = from; j <= to; j++)
            {
                if (!bMatched[j] && a[i] == b[j])
                {
                    aMatched[i] = bMatched[j] = true;
                    matches++;
                    break;
                }
            }
        }

        if (matches == 0)
        {
            return 0;
        }

        var transpositions = 0;
        var k = 0;
        for (var i = 0; i < a.Length; i++)
        {
            if (!aMatched[i])
            {
                continue;
            }

            while (!bMatched[k])
            {
                k++;
            }

            if (a[i] != b[k])
            {
                transpositions++;
            }

            k++;
        }

        double m = matches;
        var jaro = ((m / a.Length) + (m / b.Length) + ((m - (transpositions / 2.0)) / m)) / 3.0;
        var prefix = 0;
        while (prefix < Math.Min(4, Math.Min(a.Length, b.Length)) && a[prefix] == b[prefix])
        {
            prefix++;
        }

        return jaro + (prefix * 0.1 * (1 - jaro));
    }
}
