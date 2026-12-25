using Promotions.Core.Compliance;
using Promotions.Core.Domain;

namespace Promotions.Core.Pricing;

public enum PricingStrategy
{
    /// <summary>The cheapest total any mix of the offers can give.</summary>
    Optimal,

    /// <summary>Offers in catalogue order. Kept as a baseline for comparison.</summary>
    Priority,
}

/// <summary>Prices baskets. Stateless and safe to share between threads.</summary>
public sealed class PricingEngine(PromotionLaw law, SolverLimits? limits = null)
{
    public const int MaxUnits = 200;

    private readonly SolverLimits _limits = limits ?? SolverLimits.Default;

    public PricedBasket Price(Catalogue catalogue, Basket basket, PricingStrategy strategy = PricingStrategy.Optimal)
    {
        ArgumentNullException.ThrowIfNull(catalogue);
        ArgumentNullException.ThrowIfNull(basket);
        var units = Unpack(catalogue, basket);
        var problem = new ProblemBuilder(law, _limits).Build(units, catalogue.Offers, basket);
        var plan = strategy == PricingStrategy.Priority
            ? PriorityOptimiser.Solve(problem)
            : new OfferOptimiser(_limits).Solve(problem);
        return Receipt(problem, plan, new OutcomeExplainer(law).Explain(catalogue.Offers, problem, plan, basket));
    }

    private static List<Product> Unpack(Catalogue catalogue, Basket basket)
    {
        var products = catalogue.Products.ToDictionary(p => p.Sku, StringComparer.Ordinal);
        var units = new List<Product>();
        foreach (var line in basket.Lines)
        {
            if (!products.TryGetValue(line.Sku, out var product))
            {
                throw new PromotionException($"Unknown product '{line.Sku}'.");
            }

            if (line.Quantity is < 1 or > MaxUnits || units.Count + line.Quantity > MaxUnits)
            {
                throw new PromotionException($"A basket holds 1 to {MaxUnits} items.");
            }

            units.AddRange(Enumerable.Repeat(product, line.Quantity));
        }

        return units;
    }

    private static PricedBasket Receipt(PricingProblem problem, Plan plan, List<OfferOutcome> outcomes)
    {
        var itemSaving = new long[problem.Units.Count];
        var usedBy = new (Bundle Bundle, int Number)?[problem.Units.Count];
        var next = new int[problem.Classes.Count];
        for (var n = 0; n < plan.Bundles.Count; n++)
        {
            foreach (var (c, saving) in plan.Bundles[n].Shares)
            {
                var unit = problem.Classes[c].Units[next[c]++];
                itemSaving[unit] = saving;
                usedBy[unit] = (plan.Bundles[n], n + 1);
            }
        }

        var basketSaving = new long[problem.Units.Count];
        var applied = plan.Bundles
            .GroupBy(b => b.Offer)
            .Select(g => new AppliedOffer(g.Key.Id, g.Key.Name, g.Count(), g.Sum(b => b.SavingPence)))
            .ToList();
        if (plan.BasketOffer is { } offer)
        {
            var paid = problem.Units.Select((u, i) => offer.Counts(u) ? u.PricePence - itemSaving[i] : 0).ToArray();
            var saving = offer.SavingOn(paid.Sum());
            basketSaving = PennyAllocator.Allocate(saving, paid, paid);
            applied.Add(new AppliedOffer(offer.Id, offer.Name, 1, saving));
        }

        var units = problem.Units
            .Select((u, i) => new PricedUnit(
                i + 1, u.Sku, u.Name, u.PricePence, itemSaving[i], basketSaving[i], usedBy[i]?.Bundle.Offer.Id, usedBy[i]?.Number))
            .ToList();
        return new PricedBasket(
            units,
            applied,
            outcomes,
            problem.SubtotalPence,
            itemSaving.Sum() + basketSaving.Sum(),
            plan.Proven,
            plan.Proven ? 0 : plan.UpperBoundPence - plan.SavingPence);
    }
}
