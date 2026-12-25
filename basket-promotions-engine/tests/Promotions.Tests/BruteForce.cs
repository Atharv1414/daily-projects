using Promotions.Core.Compliance;
using Promotions.Core.Domain;

namespace Promotions.Tests;

/// <summary>
/// A second pricing engine that shares only the penny-splitting rule with the real one. It tries every way of splitting the basket into
/// offers, item by item, so it is hopelessly slow and easy to believe.
/// </summary>
internal sealed class BruteForce(Catalogue catalogue, Basket basket)
{
    private readonly List<Product> _items = basket.Lines
        .SelectMany(l => Enumerable.Repeat(catalogue.Products.Single(p => p.Sku == l.Sku), l.Quantity))
        .ToList();

    private readonly List<Offer> _offers = catalogue.Offers.Where(o =>
        o.Starts <= basket.Date && o.Ends >= basket.Date
        && (o.Nations.Count == 0 || o.Nations.Contains(basket.Nation))
        && (!o.MembersOnly || basket.IsMember)
        && (o.Coupon is null || (basket.Coupons ?? []).Contains(o.Coupon))).ToList();

    public long CheapestTotal()
    {
        var groups = Groups();
        return Walk(0, new long[_items.Count], []);

        // Decide the first undecided item: leave it at full price, or put it in one of the groups that hold it.
        long Walk(int decided, long[] saving, Dictionary<string, int> times)
        {
            var item = int.TrailingZeroCount(~decided);
            if (item >= _items.Count)
            {
                return Finish(saving);
            }

            var best = Walk(decided | (1 << item), saving, times);
            foreach (var (mask, offer, shares) in groups.Where(g => (g.Mask >> item & 1) == 1 && (g.Mask & decided) == 0))
            {
                var count = times.GetValueOrDefault(offer.Id);
                if (count < (offer.MaxPerBasket ?? int.MaxValue))
                {
                    var next = saving.Zip(shares, (a, b) => a + b).ToArray();
                    best = Math.Min(best, Walk(decided | mask, next, new(times) { [offer.Id] = count + 1 }));
                }
            }

            return best;
        }
    }

    private long Finish(long[] saving)
    {
        var total = _items.Sum(i => i.PricePence) - saving.Sum();
        var basketSaving = _offers.OfType<BasketOffer>().Select(o =>
        {
            var spend = _items.Select((p, i) => (p, i)).Where(x => o.Counts(x.p)).Sum(x => x.p.PricePence - saving[x.i]);
            return o switch
            {
                SpendAndSaveOffer s when spend >= s.MinimumSpendPence => s.SavePence,
                BasketPercentOffer p when spend >= p.MinimumSpendPence => spend * p.PercentOff / 100,
                _ => 0,
            };
        }).DefaultIfEmpty(0).Max();
        return total - basketSaving;
    }

    private List<(int Mask, ItemOffer Offer, long[] Shares)> Groups()
    {
        var found = new List<(int, ItemOffer, long[])>();
        foreach (var offer in _offers.OfType<ItemOffer>())
        {
            for (var mask = 1; mask < 1 << _items.Count; mask++)
            {
                var chosen = Enumerable.Range(0, _items.Count).Where(i => (mask >> i & 1) == 1).ToList();
                var saving = Saving(offer, chosen.ConvertAll(i => _items[i]));
                if (saving <= 0)
                {
                    continue;
                }

                // Same order as the engine: dearest first.
                var ordered = chosen.OrderByDescending(i => _items[i].PricePence).ToList();
                var caps = ordered.ConvertAll(i => Math.Max(0, _items[i].PricePence - Floor(_items[i])));
                if (caps.Sum() < saving)
                {
                    continue;
                }

                var split = Core.Pricing.PennyAllocator.Allocate(saving, ordered.ConvertAll(i => _items[i].PricePence), caps);
                var shares = new long[_items.Count];
                for (var i = 0; i < ordered.Count; i++)
                {
                    shares[ordered[i]] = split[i];
                }

                found.Add((mask, offer, shares));
            }
        }

        return found;
    }

    private long Floor(Product p) => PromotionLaw.Current.FloorPence(p, basket.Nation, basket.Date);

    /// <summary>Best saving from using the offer on exactly these items, or zero if it cannot be.</summary>
    private long Saving(ItemOffer offer, List<Product> items)
    {
        if (items.Exists(p => PromotionLaw.Current.Bars(offer, p, basket.Nation, basket.Date)))
        {
            return 0;
        }

        var sum = items.Sum(p => p.PricePence);
        switch (offer)
        {
            case MultiBuyOffer o:
                return items.Count == o.Quantity && items.TrueForAll(o.Pool.Matches) ? sum - o.PricePence : 0;
            case CheapestDiscountedOffer o:
                return items.Count == o.Quantity && items.TrueForAll(o.Pool.Matches)
                    ? items.Min(p => p.PricePence) * o.PercentOff / 100
                    : 0;
            case BuyGetOffer o:
                return items.Count != o.BuyQuantity + 1
                    ? 0
                    : Enumerable.Range(0, items.Count)
                        .Where(g => o.Get.Matches(items[g]) && items.Where((_, i) => i != g).All(o.Buy.Matches))
                        .Select(g => items[g].PricePence * o.PercentOff / 100)
                        .DefaultIfEmpty(0)
                        .Max();
            case MealDealOffer o:
                return items.Count == o.Slots.Count && Fill(o, items, 0) ? sum - o.PricePence : 0;
            case ReducedPriceOffer o:
                return items.Count == 1 && o.Pool.Matches(items[0])
                    ? o.PricePence is { } price ? sum - price : sum * o.PercentOff!.Value / 100
                    : 0;
            default:
                return 0;
        }
    }

    private static bool Fill(MealDealOffer offer, List<Product> items, int slot) =>
        slot == offer.Slots.Count
        || items.Where(offer.Slots[slot].Matches).Any(p =>
        {
            var rest = items.ToList();
            rest.Remove(p);
            return Fill(offer, rest, slot + 1);
        });
}
