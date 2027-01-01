using Kidney.Domain;

namespace Kidney.Optimiser;

/// <summary>At most one chosen exchange may involve two or more of these three.</summary>
internal readonly record struct Trio(int A, int B, int C)
{
    public bool AppliesTo(Exchange exchange)
    {
        var inside = 0;
        foreach (var m in exchange.Members)
        {
            inside += m == A || m == B || m == C ? 1 : 0;
        }

        return inside >= 2;
    }
}

/// <summary>
/// Finds rules that a fractional answer breaks. Half of each of three overlapping swaps obeys "nobody is
/// used more than once", yet adds up to one and a half exchanges among three people. These rules forbid that,
/// and nothing that a real plan could do.
/// </summary>
internal static class TrioRules
{
    private const double Margin = 0.02;
    private const int AtMost = 40;

    public static List<Trio> Broken(PackingProblem problem, double[] shares)
    {
        var together = new Dictionary<(int, int), double>();
        var allThree = new Dictionary<Trio, double>();
        var neighbours = new SortedDictionary<int, SortedSet<int>>();
        for (var c = 0; c < shares.Length; c++)
        {
            if (shares[c] <= 1e-6)
            {
                continue;
            }

            int[] m = [.. problem.Exchanges[c].Members.Order()];
            for (var i = 0; i < m.Length; i++)
            {
                for (var j = i + 1; j < m.Length; j++)
                {
                    together[(m[i], m[j])] = together.GetValueOrDefault((m[i], m[j])) + shares[c];
                    Link(neighbours, m[i], m[j]);
                    Link(neighbours, m[j], m[i]);
                }
            }

            if (m.Length == 3)
            {
                var trio = new Trio(m[0], m[1], m[2]);
                allThree[trio] = allThree.GetValueOrDefault(trio) + shares[c];
            }
        }

        var broken = new Dictionary<Trio, double>();
        foreach (var (middle, near) in neighbours)
        {
            foreach (var a in near)
            {
                foreach (var b in near)
                {
                    if (a >= b)
                    {
                        continue;
                    }

                    int[] m = [.. new[] { a, b, middle }.Order()];
                    var trio = new Trio(m[0], m[1], m[2]);
                    var total = together.GetValueOrDefault((m[0], m[1])) + together.GetValueOrDefault((m[0], m[2]))
                        + together.GetValueOrDefault((m[1], m[2])) - 2 * allThree.GetValueOrDefault(trio);
                    if (total > 1 + Margin)
                    {
                        broken[trio] = total;
                    }
                }
            }
        }

        return [.. broken.OrderByDescending(x => x.Value).ThenBy(x => x.Key.A).ThenBy(x => x.Key.B).ThenBy(x => x.Key.C).Take(AtMost).Select(x => x.Key)];
    }

    private static void Link(SortedDictionary<int, SortedSet<int>> neighbours, int from, int to)
    {
        if (!neighbours.TryGetValue(from, out var near))
        {
            neighbours[from] = near = [];
        }

        near.Add(to);
    }
}
