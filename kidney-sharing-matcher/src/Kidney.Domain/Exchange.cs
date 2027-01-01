using System.Collections.Immutable;

namespace Kidney.Domain;

/// <summary>
/// Two or three entries whose donors give in a ring: each member's donor gives to the next member's
/// recipient and the last gives to the first. With an altruist first, the last kidney goes to the waiting
/// list, so the ring is really a chain.
/// </summary>
/// <param name="BackArcs">
/// How many neighbouring members could also swap directly. Each one is a two-way exchange that could
/// still go ahead if the third member drops out.
/// </param>
public sealed record Exchange(ImmutableArray<int> Members, bool IsChain, int BackArcs, long Weight)
{
    public int Size => Members.Length;

    /// <summary>A two-way exchange, or a three-way with a two-way inside it.</summary>
    public bool IsEffectivePair => Size == 2 || BackArcs > 0;

    public bool HasGift(int from, int to)
    {
        var at = Members.IndexOf(from);
        return at >= 0 && Members[(at + 1) % Size] == to;
    }

    public static Exchange Create(CompatibilityGraph graph, params ReadOnlySpan<int> ring)
    {
        ArgumentNullException.ThrowIfNull(graph);
        var n = ring.Length;
        var start = 0;
        var altruists = 0;
        for (var i = 0; i < n; i++)
        {
            if (graph.Participants[ring[i]].IsAltruist)
            {
                altruists++;
                start = i;
            }
        }

        if (n is < 2 or > 3 || altruists > 1)
        {
            throw new ArgumentException("An exchange has two or three members and at most one altruist.", nameof(ring));
        }

        if (altruists == 0)
        {
            for (var i = 1; i < n; i++)
            {
                start = ring[i] < ring[start] ? i : start;
            }
        }

        var members = ImmutableArray.CreateBuilder<int>(n);
        var weight = 0L;
        var backArcs = 0;
        for (var i = 0; i < n; i++)
        {
            var from = ring[(start + i) % n];
            var to = ring[(start + i + 1) % n];
            if (!graph.HasArc(from, to))
            {
                throw new ArgumentException($"Entry {from} cannot give to entry {to}.", nameof(ring));
            }

            members.Add(from);
            weight += graph.Score(from, to);
            backArcs += n == 3 && graph.HasArc(to, from) ? 1 : 0;
        }

        return new Exchange(members.MoveToImmutable(), altruists == 1, backArcs, weight);
    }
}

public static class ExchangeFinder
{
    /// <summary>Every possible exchange, in a fixed order.</summary>
    public static ImmutableArray<Exchange> FindAll(CompatibilityGraph graph)
    {
        ArgumentNullException.ThrowIfNull(graph);
        var found = ImmutableArray.CreateBuilder<Exchange>();
        for (var i = 0; i < graph.Count; i++)
        {
            foreach (var j in graph.TargetsOf(i))
            {
                if (j < i)
                {
                    continue; // i is the lowest-numbered member, so each ring is met once
                }

                if (graph.HasArc(j, i))
                {
                    found.Add(Exchange.Create(graph, i, j));
                }

                foreach (var k in graph.TargetsOf(j))
                {
                    if (k > i && graph.HasArc(k, i) && Altruists(graph, i, j, k) <= 1)
                    {
                        found.Add(Exchange.Create(graph, i, j, k));
                    }
                }
            }
        }

        return found.ToImmutable();
    }

    private static int Altruists(CompatibilityGraph graph, int i, int j, int k) =>
        (graph.Participants[i].IsAltruist ? 1 : 0)
        + (graph.Participants[j].IsAltruist ? 1 : 0)
        + (graph.Participants[k].IsAltruist ? 1 : 0);
}
