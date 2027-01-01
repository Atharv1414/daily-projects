using System.Collections.Immutable;
using Kidney.Domain;

namespace Kidney.Application;

public enum FallbackKind
{
    /// <summary>Nothing can be saved. Everyone goes back to the pool.</summary>
    None,

    /// <summary>A two-way exchange that was inside the failed three-way.</summary>
    SmallerExchange,

    /// <summary>The altruist gives straight to someone on the waiting list.</summary>
    WaitingListOnly,
}

public sealed record Fallback(FallbackKind Kind, ImmutableArray<int> Members)
{
    public static Fallback None { get; } = new(FallbackKind.None, []);

    public int Transplants => Kind == FallbackKind.WaitingListOnly ? 1 : Members.Length;
}

/// <summary>What can still go ahead after somebody drops out or a laboratory test comes back positive.</summary>
public static class FallbackPlanner
{
    /// <param name="graph">The pool the exchange came from.</param>
    /// <param name="ring">The exchange that failed.</param>
    /// <param name="isOut">True for an entry that can no longer take part.</param>
    /// <param name="isBlocked">True for a donor and recipient who have been found not to match.</param>
    public static Fallback Plan(
        CompatibilityGraph graph, ImmutableArray<int> ring, Func<int, bool> isOut, Func<int, int, bool> isBlocked)
    {
        ArgumentNullException.ThrowIfNull(graph);
        ArgumentNullException.ThrowIfNull(isOut);
        ArgumentNullException.ThrowIfNull(isBlocked);
        bool CanGive(int from, int to) => graph.HasArc(from, to) && !isBlocked(from, to);

        int[] left = [.. ring.Where(m => !isOut(m))];
        var best = Fallback.None;
        var bestScore = long.MinValue;
        for (var i = 0; i < left.Length; i++)
        {
            for (var j = i + 1; j < left.Length; j++)
            {
                var (a, b) = (left[i], left[j]);
                if (!CanGive(a, b) || !CanGive(b, a) || graph.Score(a, b) + graph.Score(b, a) <= bestScore)
                {
                    continue;
                }

                best = new Fallback(FallbackKind.SmallerExchange, Exchange.Create(graph, a, b).Members);
                bestScore = graph.Score(a, b) + graph.Score(b, a);
            }
        }

        if (best.Kind == FallbackKind.None && left.FirstOrDefault(m => graph.Participants[m].IsAltruist, -1) is >= 0 and var altruist)
        {
            return new Fallback(FallbackKind.WaitingListOnly, [altruist]);
        }

        return best;
    }
}
