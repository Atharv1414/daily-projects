using Promotions.Core.Domain;

namespace Promotions.Core.Pricing;

/// <param name="Sku">Product to add.</param>
/// <param name="Name">Its name.</param>
/// <param name="NewTotalPence">Total to pay with it in the basket.</param>
/// <param name="ExtraPence">Change in the total. Zero or less means the item costs nothing.</param>
/// <param name="ShelfPence">What it costs on its own.</param>
public sealed record Suggestion(string Sku, string Name, long NewTotalPence, long ExtraPence, long ShelfPence);

/// <summary>
/// Finds products that would complete an offer and cost the shopper at most half their shelf price to add. Each one is
/// checked by pricing the whole basket again, never by guessing from the offer text.
/// </summary>
public sealed class FreeItemFinder(PricingEngine engine)
{
    private const int MaxCandidates = 40;

    public IReadOnlyList<Suggestion> Find(Catalogue catalogue, Basket basket, int take = 3)
    {
        ArgumentNullException.ThrowIfNull(catalogue);
        ArgumentNullException.ThrowIfNull(basket);
        var now = engine.Price(catalogue, basket);
        if (now.Units.Count is 0 or >= PricingEngine.MaxUnits)
        {
            return [];
        }

        var bySku = catalogue.Products.ToDictionary(p => p.Sku, StringComparer.Ordinal);
        var held = now.Units.Select(u => bySku[u.Sku]).ToList();
        var nearly = catalogue.Offers
            .OfType<ItemOffer>()
            .Where(o => o is not ReducedPriceOffer && Eligibility.Check(o, basket) is null)
            .Where(o => OfferRoles.Of(o).Any(r => held.Exists(r.Matches)))
            .SelectMany(OfferRoles.Of)
            .ToList();
        return catalogue.Products
            .Where(p => !p.IsAlcohol && nearly.Exists(r => r.Matches(p)))
            .OrderBy(p => p.PricePence)
            .Take(MaxCandidates)
            .Select(p =>
            {
                var total = engine.Price(catalogue, basket with { Lines = [.. basket.Lines, new BasketLine(p.Sku, 1)] }).TotalPence;
                return new Suggestion(p.Sku, p.Name, total, total - now.TotalPence, p.PricePence);
            })
            .Where(s => s.ExtraPence * 2 <= s.ShelfPence)
            .OrderBy(s => s.ExtraPence)
            .ThenByDescending(s => s.ShelfPence)
            .Take(take)
            .ToList();
    }
}
