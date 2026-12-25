using Promotions.Core.Domain;
using Promotions.Core.Pricing;
using static Promotions.Tests.Make;

namespace Promotions.Tests;

public class OfferTests
{
    private static readonly Product[] Items = [Item("X", 300, "a"), Item("Y", 200, "a"), Item("Z", 100, "a", "b"), Item("Q", 500, "c")];

    private static PricedBasket Price(Offer[] offers, params (string, int)[] lines) =>
        Engine().Price(new Catalogue(Items, offers), Basket(lines));

    [Fact]
    public void Multibuy_goes_on_the_dearest_items()
    {
        var priced = Price([Any(2, 350)], ("X", 1), ("Y", 1), ("Z", 1));
        Assert.Equal(450, priced.TotalPence);
    }

    [Fact]
    public void Three_for_two_groups_items_to_make_the_most_expensive_ones_free()
    {
        // X X X + Z Z Z frees 300 + 100. Mixing them would free only 100 + 100.
        var priced = Price([CheapestFree(3)], ("X", 3), ("Z", 3));
        Assert.Equal(1200 - 400, priced.TotalPence);
    }

    [Fact]
    public void Offer_that_would_raise_the_price_is_left_out()
    {
        var priced = Price([Any(2, 900)], ("X", 1), ("Y", 1));
        Assert.Equal(500, priced.TotalPence);
        Assert.Equal(OfferStatus.BeatenByBetter, priced.StatusOf("MULTI"));
    }

    [Fact]
    public void A_unit_is_never_used_by_two_offers()
    {
        var priced = Price([Any(2, 350), CheapestFree(2)], ("X", 1), ("Y", 1));
        Assert.Equal(300, priced.TotalPence);
        Assert.Single(priced.Applied);
    }

    [Fact]
    public void Limit_per_basket_is_respected()
    {
        var priced = Price([Any(2, 350) with { MaxPerBasket = 1 }], ("X", 4));
        Assert.Equal(350 + 600, priced.TotalPence);
    }

    [Fact]
    public void Item_offers_are_held_back_when_they_would_lose_a_bigger_basket_offer()
    {
        // Two multibuys save £3 but drop the spend to £9. One keeps it at £10.50 and unlocks £4 off.
        Offer[] offers = [Any(2, 450), new SpendAndSaveOffer { Id = "SPEND", Name = "SPEND", MinimumSpendPence = 1000, SavePence = 400 }];
        var priced = Price(offers, ("X", 4));
        Assert.Equal(1200 - 150 - 400, priced.TotalPence);
        Assert.True(priced.ProvenOptimal);
    }

    [Fact]
    public void Minimum_spend_is_met_exactly_at_the_threshold()
    {
        var spend = new SpendAndSaveOffer { Id = "SPEND", Name = "SPEND", MinimumSpendPence = 500, SavePence = 100 };
        Assert.Equal(400, Price([spend], ("Q", 1)).TotalPence);
        Assert.Equal(500, Price([spend with { MinimumSpendPence = 501 }], ("Q", 1)).TotalPence);
    }

    [Fact]
    public void Only_one_basket_offer_is_used()
    {
        Offer[] offers =
        [
            new BasketPercentOffer { Id = "TEN", Name = "TEN", PercentOff = 10 },
            new BasketPercentOffer { Id = "TWENTY", Name = "TWENTY", PercentOff = 20 },
        ];
        var priced = Price(offers, ("Q", 2));
        Assert.Equal(800, priced.TotalPence);
        Assert.Equal(OfferStatus.BeatenByBetter, priced.StatusOf("TEN"));
    }

    [Theory]
    [InlineData(1, OfferStatus.NotEnoughItems, "One more item needed.")]
    [InlineData(2, OfferStatus.Applied, "Used once.")]
    [InlineData(4, OfferStatus.Applied, "Used 2 times.")]
    public void Outcome_says_how_close_the_offer_was(int quantity, OfferStatus status, string detail)
    {
        var outcome = Price([Any(2, 350)], ("X", quantity)).Outcomes.Single();
        Assert.Equal((status, detail), (outcome.Status, outcome.Detail));
    }

    [Fact]
    public void One_item_that_suits_two_slots_is_counted_once()
    {
        var meal = new MealDealOffer { Id = "MEAL", Name = "MEAL", Slots = [Selector.Tag("a"), Selector.Tag("b")], PricePence = 100 };
        Assert.Equal("One more item needed.", Price([meal], ("Z", 1)).Outcomes.Single().Detail);
        Assert.Equal(100, Price([meal], ("Z", 1), ("X", 1)).TotalPence);
    }

    [Fact]
    public void Offers_outside_their_dates_nation_membership_or_coupon_say_so()
    {
        Offer[] offers =
        [
            Any(2, 350, id: "OLD") with { Ends = Today.AddDays(-1) },
            Any(2, 350, id: "WALES") with { Nations = [Nation.Wales] },
            Any(2, 350, id: "MEMBER") with { MembersOnly = true },
            Any(2, 350, id: "COUPON") with { Coupon = "SAVE" },
        ];
        var priced = Price(offers, ("X", 2));
        Assert.Equal(600, priced.TotalPence);
        Assert.Equal(
            [OfferStatus.NotRunning, OfferStatus.NotInThisNation, OfferStatus.MembersOnly, OfferStatus.CouponNeeded],
            priced.Outcomes.Select(o => o.Status));
    }

    [Fact]
    public void Coupon_is_matched_without_regard_to_case()
    {
        var basket = Basket(("X", 2)) with { Coupons = ["save"] };
        var priced = Engine().Price(new Catalogue(Items, [Any(2, 350) with { Coupon = "SAVE" }]), basket);
        Assert.Equal(350, priced.TotalPence);
    }

    [Theory]
    [InlineData("NOPE", 1)]
    [InlineData("X", 0)]
    [InlineData("X", -3)]
    [InlineData("X", 201)]
    public void Bad_lines_are_refused(string sku, int quantity) =>
        Assert.Throws<PromotionException>(() => Price([], (sku, quantity)));

    [Fact]
    public void Suggestion_is_priced_for_real_and_can_be_free()
    {
        var catalogue = new Catalogue(Items, [CheapestFree(2)]);
        var found = new FreeItemFinder(Engine()).Find(catalogue, Basket(("X", 1)));
        Assert.Contains(found, s => s is { Sku: "X", ExtraPence: 0, NewTotalPence: 300 });
    }
}
