using System.Globalization;
using Promotions.Core.Compliance;
using Promotions.Core.Domain;

namespace Promotions.Core.Pricing;

/// <summary>Applies eligibility and the law, groups identical units and generates bundles.</summary>
internal sealed class ProblemBuilder(PromotionLaw law, SolverLimits limits)
{
    public PricingProblem Build(IReadOnlyList<Product> units, IReadOnlyList<Offer> offers, Basket basket)
    {
        var open = offers.Where(o => Eligibility.Check(o, basket) is null).ToList();
        var itemOffers = open.OfType<ItemOffer>().ToList();
        var basketOffers = open.OfType<BasketOffer>().ToList();
        var pools = itemOffers.ConvertAll(o => (Offer: o, Roles: OfferRoles.Of(o)));

        var classes = units
            .Select((product, index) => (product, index))
            .GroupBy(u => Signature(u.product, pools, basketOffers, basket))
            .Select(g => new UnitClass(
                g.First().product.PricePence,
                law.FloorPence(g.First().product, basket.Nation, basket.Date),
                g.Select(u => u.index).ToList()))
            .OrderByDescending(c => c.PricePence)
            .ThenBy(c => c.Units[0])
            .ToList();

        var stock = classes.ConvertAll(c => c.Count);
        var generator = new BundleGenerator(classes, limits.BundlesPerOffer);
        foreach (var (offer, roles) in pools)
        {
            var filled = roles
                .Select(role => (IReadOnlyList<int>)Enumerable.Range(0, classes.Count)
                    .Where(c => Fits(role, units[classes[c].Units[0]], offer, basket))
                    .ToList())
                .ToList();
            if (filled.Any(p => p.Count == 0))
            {
                continue;
            }

            int? token = null;
            if (offer.MaxPerBasket is { } max)
            {
                token = stock.Count;
                stock.Add(max);
            }

            generator.Expand(offer, filled, token);
        }

        return new PricingProblem
        {
            Units = units,
            Classes = classes,
            Stock = stock,
            Bundles = generator.Bundles,
            BasketOffers = basketOffers,
            TruncatedClasses = generator.TruncatedClasses,
            FloorBlocked = generator.FloorBlocked,
        };
    }

    private bool Fits(Selector role, Product product, ItemOffer offer, Basket basket) =>
        role.Matches(product) && !law.Bars(offer, product, basket.Nation, basket.Date);

    private string Signature(
        Product product,
        List<(ItemOffer Offer, IReadOnlyList<Selector> Roles)> pools,
        List<BasketOffer> basketOffers,
        Basket basket)
    {
        var bits = pools.SelectMany(p => p.Roles.Select(r => Fits(r, product, p.Offer, basket)))
            .Concat(basketOffers.Select(o => o.Counts(product)))
            .Select(b => b ? '1' : '0');
        var floor = law.FloorPence(product, basket.Nation, basket.Date);
        return string.Create(CultureInfo.InvariantCulture, $"{product.PricePence}|{floor}|{string.Concat(bits)}");
    }
}

/// <summary>The groups of products an offer asks for.</summary>
internal static class OfferRoles
{
    public static IReadOnlyList<Selector> Of(ItemOffer offer) => offer switch
    {
        MultiBuyOffer o => [o.Pool],
        CheapestDiscountedOffer o => [o.Pool],
        BuyGetOffer o => [o.Buy, o.Get],
        MealDealOffer o => o.Slots,
        ReducedPriceOffer o => [o.Pool],
        _ => throw new PromotionException($"Offer {offer.Id} has a kind this engine does not know."),
    };
}

/// <summary>Whether the shopper may use an offer at all, before looking at items.</summary>
internal static class Eligibility
{
    public static OfferStatus? Check(Offer offer, Basket basket)
    {
        if (basket.Date < offer.Starts || basket.Date > offer.Ends)
        {
            return OfferStatus.NotRunning;
        }

        if (offer.Nations.Count > 0 && !offer.Nations.Contains(basket.Nation))
        {
            return OfferStatus.NotInThisNation;
        }

        if (offer.MembersOnly && !basket.IsMember)
        {
            return OfferStatus.MembersOnly;
        }

        var hasCoupon = offer.Coupon is null
            || (basket.Coupons ?? []).Contains(offer.Coupon, StringComparer.OrdinalIgnoreCase);
        return hasCoupon ? null : OfferStatus.CouponNeeded;
    }
}
