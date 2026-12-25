using System.Diagnostics;
using Promotions.Core.Domain;
using Promotions.Core.Pricing;

namespace Promotions.Cli;

/// <param name="Baskets">Number of baskets priced.</param>
/// <param name="Overcharged">Baskets where catalogue order cost the shopper more.</param>
/// <param name="ExtraPence">Total of those differences.</param>
/// <param name="WorstPence">Largest single difference.</param>
/// <param name="OptimalSalesPence">Takings under the best mix.</param>
/// <param name="Unproven">Baskets where the engine hit a limit.</param>
/// <param name="LatencyMicroseconds">Time to price one basket, sorted.</param>
internal sealed record SimulationResult(
    int Baskets,
    int Overcharged,
    long ExtraPence,
    long WorstPence,
    long OptimalSalesPence,
    int Unproven,
    double[] LatencyMicroseconds)
{
    public double Percentile(double p) => LatencyMicroseconds[(int)Math.Min(LatencyMicroseconds.Length - 1, p * LatencyMicroseconds.Length)];
}

/// <summary>Seeded shopping trips, priced both ways.</summary>
internal static class Simulation
{
    public static SimulationResult Run(PricingEngine engine, Catalogue catalogue, int baskets, int items, int seed)
    {
        var random = new Random(seed);
        var trips = Enumerable.Range(0, baskets).Select(_ => Trip(random, catalogue, items)).ToList();
        foreach (var trip in trips.Take(200))
        {
            engine.Price(catalogue, trip); // Let the JIT settle before timing.
        }

        var latency = new double[baskets];
        var (overcharged, extra, worst, sales, unproven) = (0, 0L, 0L, 0L, 0);
        for (var i = 0; i < baskets; i++)
        {
            var start = Stopwatch.GetTimestamp();
            var best = engine.Price(catalogue, trips[i]);
            latency[i] = Stopwatch.GetElapsedTime(start).TotalMicroseconds;
            var gap = engine.Price(catalogue, trips[i], PricingStrategy.Priority).TotalPence - best.TotalPence;
            sales += best.TotalPence;
            unproven += best.ProvenOptimal ? 0 : 1;
            overcharged += gap > 0 ? 1 : 0;
            extra += gap;
            worst = Math.Max(worst, gap);
        }

        Array.Sort(latency);
        return new SimulationResult(baskets, overcharged, extra, worst, sales, unproven, latency);
    }

    /// <summary>People shop in clusters, so half the picks come from the department of the item before.</summary>
    internal static Basket Trip(Random random, Catalogue catalogue, int items)
    {
        var picks = new List<Product>();
        var size = random.Next(Math.Max(1, items / 2), (items * 3 / 2) + 1);
        while (picks.Count < size)
        {
            var near = picks.Count > 0 && random.NextDouble() < 0.5
                ? catalogue.Products.Where(p => p.Department == picks[^1].Department).ToList()
                : catalogue.Products;
            picks.Add(near[random.Next(near.Count)]);
        }

        return new Basket(
            picks.GroupBy(p => p.Sku).Select(g => new BasketLine(g.Key, g.Count())).ToList(),
            (Nation)random.Next(4),
            new DateOnly(2026, 12, 14).AddDays(random.Next(7)),
            random.NextDouble() < 0.4,
            random.NextDouble() < 0.15 ? ["STUDENT10"] : []);
    }
}
