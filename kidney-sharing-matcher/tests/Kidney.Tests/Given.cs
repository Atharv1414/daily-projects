using Kidney.Application;
using Kidney.Domain;

namespace Kidney.Tests;

/// <summary>Small pools with a known shape.</summary>
internal static class Given
{
    private const string Plain = "A1 A2 B7 B8 DR1 DR4";

    public static Participant Pair(string id, int age = 40, string antibodies = "", BloodGroup donor = BloodGroup.O, BloodGroup patient = BloodGroup.O, string donorTissue = Plain, string patientTissue = Plain, int runs = 0, int sensitisation = 0) =>
        new(id, "Ashport", new Donor(donor, AntigenSet.ParseTissueType(donorTissue), age),
            new Recipient(patient, AntigenSet.ParseTissueType(patientTissue), AntigenSet.Parse(antibodies), sensitisation), runs);

    public static Participant Altruist(string id) =>
        new(id, "Ashport", new Donor(BloodGroup.O, AntigenSet.ParseTissueType(Plain), 40), null);

    /// <summary>
    /// A pool where exactly the listed gifts are possible. Everyone is compatible on paper, and the rest are ruled out.
    /// </summary>
    public static CompatibilityGraph Gifts(int pairs, params (int From, int To)[] gifts)
    {
        string Id(int i) => $"P{i:00}";
        var allowed = gifts.Select(g => (Id(g.From), Id(g.To))).ToHashSet();
        var ruledOut = new HashSet<(string, string)>();
        for (var i = 0; i < pairs; i++)
        {
            for (var j = 0; j < pairs; j++)
            {
                if (!allowed.Contains((Id(i), Id(j))))
                {
                    ruledOut.Add((Id(i), Id(j)));
                }
            }
        }

        return CompatibilityGraph.Build(Enumerable.Range(0, pairs).Select(i => Pair(Id(i))), ruledOut);
    }

    public static CompatibilityGraph RandomPool(int seed, int pairs, int altruists)
    {
        var generator = new PoolGenerator(seed);
        return CompatibilityGraph.Build([.. generator.Pairs(pairs), .. generator.Altruists(altruists)]);
    }

    /// <summary>A small pool where each gift is possible with a fixed chance, so that overlaps are common.</summary>
    public static CompatibilityGraph Tangle(int seed, int pairs, double density)
    {
#pragma warning disable CA5394 // repeatable test data
        var random = new Random(seed);
        var gifts = new List<(int, int)>();
        for (var i = 0; i < pairs; i++)
        {
            for (var j = 0; j < pairs; j++)
            {
                if (i != j && random.NextDouble() < density)
                {
                    gifts.Add((i, j));
                }
            }
        }
#pragma warning restore CA5394

        return Gifts(pairs, [.. gifts]);
    }
}
