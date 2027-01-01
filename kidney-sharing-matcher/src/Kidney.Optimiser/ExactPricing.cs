using Kidney.Domain;

namespace Kidney.Optimiser;

/// <summary>
/// Turns floating-point prices into whole-number ones that are right by construction: rounded up, then
/// raised wherever an exchange would still cost less than it is worth.
/// </summary>
internal static class ExactPricing
{
    private const long Unit = PriceNode.Denominator;

    /// <param name="goals">How many of the floors are earlier goals. The rest are gifts this branch insists on.</param>
    /// <returns>The prices, and the most any selection in this branch can be worth, in units of 1/Unit.</returns>
    public static (PriceNode Node, Int128 Bound) Round(
        PackingProblem problem, Decisions decisions, IReadOnlyList<Trio> trios, Relaxation relaxation, int goals)
    {
        var entries = new long[problem.Entries];
        for (var e = 0; e < entries.Length; e++)
        {
            entries[e] = (long)Math.Ceiling(Math.Max(0, relaxation.EntryPrices[e]) * Unit);
        }

        var extra = new List<(Trio Trio, long Price)>();
        for (var t = 0; t < trios.Count; t++)
        {
            var price = (long)Math.Ceiling(Math.Max(0, relaxation.TrioPrices[t]) * Unit);
            if (price > 0)
            {
                extra.Add((trios[t], price));
            }
        }

        var floors = new long[problem.Floors.Length];
        for (var f = 0; f < floors.Length; f++)
        {
            floors[f] = (long)Math.Round(Math.Max(0, relaxation.FloorPrices[f]) * Unit);
        }

        for (var c = 0; c < problem.Exchanges.Length; c++)
        {
            if (!decisions.IsFree(c))
            {
                continue;
            }

            Int128 shortfall = (Int128)problem.Values[c] * Unit;
            for (var f = 0; f < floors.Length; f++)
            {
                shortfall += (Int128)floors[f] * problem.Floors[f].Values[c];
            }

            foreach (var member in problem.Exchanges[c].Members)
            {
                shortfall -= entries[member];
            }

            foreach (var (trio, price) in extra)
            {
                shortfall -= trio.AppliesTo(problem.Exchanges[c]) ? price : 0;
            }

            if (shortfall > 0)
            {
                var first = problem.Exchanges[c].Members[0];
                entries[first] = checked(entries[first] + (long)shortfall);
            }
        }

        Int128 bound = extra.Sum(x => x.Price);
        foreach (var price in entries)
        {
            bound += price;
        }

        for (var f = 0; f < floors.Length; f++)
        {
            bound -= (Int128)problem.Floors[f].AtLeast * floors[f];
        }

        return (new PriceNode([.. entries], [.. extra.Select(x => new TrioPrice(x.Trio.A, x.Trio.B, x.Trio.C, x.Price))], [.. floors[..goals]], [.. floors[goals..]], !relaxation.Feasible), bound);
    }
}
