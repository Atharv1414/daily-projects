using Promotions.Core.Compliance;
using Promotions.Core.Domain;

namespace Promotions.Core.Pricing;

/// <summary>Says, for every offer in the catalogue, whether it was used and if not, why not.</summary>
internal sealed class OutcomeExplainer(PromotionLaw law)
{
    public List<OfferOutcome> Explain(IReadOnlyList<Offer> offers, PricingProblem problem, Plan plan, Basket basket) =>
        offers.Select(o => Explain(o, problem, plan, basket)).ToList();

    private OfferOutcome Explain(Offer offer, PricingProblem problem, Plan plan, Basket basket)
    {
        OfferOutcome Say(OfferStatus status, string detail) => new(offer.Id, offer.Name, status, detail);

        switch (Eligibility.Check(offer, basket))
        {
            case OfferStatus.NotRunning:
                return Say(OfferStatus.NotRunning, $"Not running on {basket.Date:yyyy-MM-dd}.");
            case OfferStatus.NotInThisNation:
                return Say(OfferStatus.NotInThisNation, $"Not offered in {basket.Nation}.");
            case OfferStatus.MembersOnly:
                return Say(OfferStatus.MembersOnly, "For members only.");
            case OfferStatus.CouponNeeded:
                return Say(OfferStatus.CouponNeeded, "Needs a coupon.");
            default:
                break;
        }

        if (offer is BasketOffer basketOffer)
        {
            return ExplainBasketOffer(basketOffer, problem, plan, Say);
        }

        var itemOffer = (ItemOffer)offer;
        var times = plan.Bundles.Count(b => b.Offer.Id == offer.Id);
        if (times > 0)
        {
            return Say(OfferStatus.Applied, times == 1 ? "Used once." : $"Used {times} times.");
        }

        var allowed = problem.Units.Where(u => !law.Bars(itemOffer, u, basket.Nation, basket.Date)).ToList();
        var missing = Missing(itemOffer, allowed);
        if (missing > 0 && Missing(itemOffer, problem.Units) == 0)
        {
            return Say(
                OfferStatus.RestrictedByLaw,
                $"Multibuys on less healthy food are not allowed in {basket.Nation}, and there are too few other items.");
        }

        if (missing > 0)
        {
            return Say(OfferStatus.NotEnoughItems, missing == 1 ? "One more item needed." : $"{missing} more items needed.");
        }

        return problem.FloorBlocked.Contains(offer.Id) && problem.Bundles.All(b => b.Offer.Id != offer.Id)
            ? Say(OfferStatus.RestrictedByLaw, "Would sell alcohol below the minimum unit price.")
            : Say(OfferStatus.BeatenByBetter, "Another combination of offers costs less.");
    }

    private static OfferOutcome ExplainBasketOffer(
        BasketOffer offer,
        PricingProblem problem,
        Plan plan,
        Func<OfferStatus, string, OfferOutcome> say)
    {
        if (plan.BasketOffer?.Id == offer.Id)
        {
            return say(OfferStatus.Applied, "Taken off the total.");
        }

        var shelf = problem.Units.Where(offer.Counts).Sum(u => u.PricePence);
        return shelf < Math.Max(1, offer.MinimumSpendPence)
            ? say(OfferStatus.NotEnoughItems, $"Spend {Money.Format(offer.MinimumSpendPence - shelf)} more on qualifying items.")
            : say(OfferStatus.BeatenByBetter, "Another combination of offers costs less.");
    }

    /// <summary>Fewest items that would have to be added for the offer to be usable once.</summary>
    internal static int Missing(ItemOffer offer, IReadOnlyList<Product> units)
    {
        IReadOnlyList<Selector> places = offer switch
        {
            MultiBuyOffer o => [.. Enumerable.Repeat(o.Pool, o.Quantity)],
            CheapestDiscountedOffer o => [.. Enumerable.Repeat(o.Pool, o.Quantity)],
            BuyGetOffer o => [.. Enumerable.Repeat(o.Buy, o.BuyQuantity), o.Get],
            _ => OfferRoles.Of(offer),
        };

        // Bipartite matching of places to units, so an item that suits two slots is not counted twice.
        var holder = new int[units.Count];
        Array.Fill(holder, -1);
        bool Place(int place, HashSet<int> tried)
        {
            for (var u = 0; u < units.Count; u++)
            {
                if (places[place].Matches(units[u]) && tried.Add(u) && (holder[u] < 0 || Place(holder[u], tried)))
                {
                    holder[u] = place;
                    return true;
                }
            }

            return false;
        }

        return Enumerable.Range(0, places.Count).Count(p => !Place(p, []));
    }
}
