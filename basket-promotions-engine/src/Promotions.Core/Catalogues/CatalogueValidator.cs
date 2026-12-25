using Promotions.Core.Domain;

namespace Promotions.Core.Catalogues;

/// <summary>Checks a catalogue before it can be published, and reports every problem at once.</summary>
public static class CatalogueValidator
{
    public static IReadOnlyList<string> Validate(Catalogue catalogue)
    {
        ArgumentNullException.ThrowIfNull(catalogue);
        var problems = new List<string>();
        problems.AddRange(Duplicates(catalogue.Products.Select(p => p.Sku)).Select(s => $"Product '{s}' is listed twice."));
        problems.AddRange(Duplicates(catalogue.Offers.Select(o => o.Id)).Select(s => $"Offer '{s}' is listed twice."));
        foreach (var product in catalogue.Products)
        {
            if (string.IsNullOrWhiteSpace(product.Sku) || string.IsNullOrWhiteSpace(product.Name))
            {
                problems.Add("Every product needs a code and a name.");
            }

            if (product.PricePence is < 1 or > 10_000_000)
            {
                problems.Add($"Product '{product.Sku}' needs a price from 1p to £100,000.");
            }

            if (product.AlcoholUnits < 0)
            {
                problems.Add($"Product '{product.Sku}' cannot have negative alcohol units.");
            }
        }

        foreach (var offer in catalogue.Offers)
        {
            problems.AddRange(Check(offer, catalogue.Products).Select(p => $"Offer '{offer.Id}': {p}"));
        }

        return problems;
    }

    private static IEnumerable<string> Check(Offer offer, IReadOnlyList<Product> products)
    {
        if (string.IsNullOrWhiteSpace(offer.Id) || string.IsNullOrWhiteSpace(offer.Name))
        {
            yield return "needs an id and a name.";
        }

        if (offer.Ends < offer.Starts)
        {
            yield return "ends before it starts.";
        }

        if (offer is ItemOffer { MaxPerBasket: < 1 or > 1000 })
        {
            yield return "the limit per basket must be from 1 to 1000.";
        }

        foreach (var problem in offer switch
        {
            MultiBuyOffer o => Quantity(o.Quantity, 2).Concat(Positive(o.PricePence)).Concat(Pools(products, o.Pool)),
            CheapestDiscountedOffer o => Quantity(o.Quantity, 2).Concat(Percent(o.PercentOff)).Concat(Pools(products, o.Pool)),
            BuyGetOffer o => Quantity(o.BuyQuantity, 1).Concat(Percent(o.PercentOff)).Concat(Pools(products, o.Buy, o.Get)),
            MealDealOffer o => Slots(o).Concat(Positive(o.PricePence)).Concat(Pools(products, [.. o.Slots])),
            ReducedPriceOffer o => Reduction(o).Concat(Pools(products, o.Pool)),
            SpendAndSaveOffer o => Threshold(o).Concat(o.Qualifying is null ? [] : Pools(products, o.Qualifying)),
            BasketPercentOffer o => Percent(o.PercentOff).Concat(o.Qualifying is null ? [] : Pools(products, o.Qualifying)),
            _ => ["has a kind this engine does not know."],
        })
        {
            yield return problem;
        }
    }

    private static IEnumerable<string> Quantity(int quantity, int least)
    {
        if (quantity < least || quantity > 12)
        {
            yield return $"the quantity must be from {least} to 12.";
        }
    }

    private static IEnumerable<string> Percent(int percent)
    {
        if (percent is < 1 or > 100)
        {
            yield return "the percentage must be from 1 to 100.";
        }
    }

    private static IEnumerable<string> Positive(long pence)
    {
        if (pence < 1)
        {
            yield return "the price must be at least 1p.";
        }
    }

    private static IEnumerable<string> Slots(MealDealOffer offer)
    {
        if (offer.Slots.Count is < 2 or > 5)
        {
            yield return "a meal deal has 2 to 5 parts.";
        }
    }

    private static IEnumerable<string> Reduction(ReducedPriceOffer offer)
    {
        if (offer.PercentOff is null == offer.PricePence is null)
        {
            return ["give either a percentage or a price."];
        }

        return offer.PercentOff is { } percent ? Percent(percent) : Positive(offer.PricePence!.Value);
    }

    private static IEnumerable<string> Threshold(SpendAndSaveOffer offer)
    {
        if (offer.SavePence < 1 || offer.SavePence >= offer.MinimumSpendPence)
        {
            yield return "the saving must be at least 1p and less than the minimum spend.";
        }
    }

    private static IEnumerable<string> Pools(IReadOnlyList<Product> products, params Selector[] pools)
    {
        foreach (var pool in pools)
        {
            if (pool.IsEmpty)
            {
                yield return "a group of products selects nothing.";
            }
            else if (!products.Any(pool.Matches))
            {
                yield return "a group of products matches nothing in this catalogue.";
            }
        }
    }

    private static IEnumerable<string> Duplicates(IEnumerable<string> keys) =>
        keys.GroupBy(k => k, StringComparer.Ordinal).Where(g => g.Count() > 1).Select(g => g.Key);
}
