using System.Collections.Immutable;

namespace StvCount.Domain;

/// <summary>Rules 50(2) and 52(1): ties are settled by the most recent earlier stage with unequal totals.</summary>
public static class TieBreaker
{
    /// <summary>
    /// Returns the candidates still tied after looking back. One means settled; more means a lot.
    /// With three or more tied, the first unequal stage may still leave two level at the top (or
    /// bottom); the look-back then goes on with only those.
    /// </summary>
    public static ImmutableArray<int> LookBack(IReadOnlyList<Stage> stages, ImmutableArray<int> tied, LotPurpose purpose)
    {
        ArgumentNullException.ThrowIfNull(stages);
        for (var s = stages.Count - 1; s >= 0 && tied.Length > 1; s--)
        {
            var totals = stages[s].Totals;
            var wanted = purpose == LotPurpose.SurplusOrder
                ? tied.Max(c => totals[c])
                : tied.Min(c => totals[c]);
            tied = [.. tied.Where(c => totals[c] == wanted)];
        }

        return tied;
    }
}
