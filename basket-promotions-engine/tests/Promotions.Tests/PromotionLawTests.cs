using Promotions.Core.Compliance;
using Promotions.Core.Domain;
using static Promotions.Tests.Make;

namespace Promotions.Tests;

public class PromotionLawTests
{
    private static readonly Product Crisps = Item("CRISPS", 200, "a") with { LessHealthy = true };
    private static readonly Product Wine = Item("WINE", 800, "w") with { AlcoholUnits = 9.4m };

    [Theory]
    [InlineData(Nation.England, "2025-09-30", 300)]
    [InlineData(Nation.England, "2025-10-01", 400)]
    [InlineData(Nation.Wales, "2026-03-25", 300)]
    [InlineData(Nation.Wales, "2026-03-26", 400)]
    [InlineData(Nation.Scotland, "2026-09-30", 300)]
    [InlineData(Nation.Scotland, "2026-10-01", 400)]
    [InlineData(Nation.NorthernIreland, "2026-12-16", 300)]
    public void Multibuys_on_less_healthy_food_stop_on_the_right_day(Nation nation, string date, long total)
    {
        var basket = Basket(("CRISPS", 2)) with { Nation = nation, Date = DateOnly.Parse(date, null) };
        var priced = Engine().Price(new Catalogue([Crisps], [Any(2, 300)]), basket);
        Assert.Equal(total, priced.TotalPence);
        Assert.Equal(total == 300 ? OfferStatus.Applied : OfferStatus.RestrictedByLaw, priced.StatusOf("MULTI"));
    }

    [Fact]
    public void Meal_deals_may_still_include_less_healthy_food()
    {
        var meal = new MealDealOffer { Id = "MEAL", Name = "MEAL", Slots = [Selector.Tag("a"), Selector.Tag("b")], PricePence = 250 };
        var priced = Engine().Price(new Catalogue([Crisps, Item("B", 200, "b")], [meal]), Basket(("CRISPS", 1), ("B", 1)));
        Assert.Equal(250, priced.TotalPence);
    }

    [Theory]
    [InlineData(Nation.England, 1100)]
    [InlineData(Nation.Scotland, 1600)]
    [InlineData(Nation.Wales, 1600)]
    public void Alcohol_is_never_sold_below_the_minimum_unit_price(Nation nation, long total)
    {
        // 18.8 units at 65p is £12.22, so £11 for two is illegal where a minimum applies.
        var priced = Engine().Price(new Catalogue([Wine], [Any(2, 1100, "w")]), Basket(("WINE", 2)) with { Nation = nation });
        Assert.Equal(total, priced.TotalPence);
    }

    [Fact]
    public void Floor_is_rounded_up_and_follows_the_date()
    {
        var law = PromotionLaw.Current;
        Assert.Equal(611, law.FloorPence(Wine, Nation.Wales, new DateOnly(2026, 10, 1)));
        Assert.Equal(470, law.FloorPence(Wine, Nation.Wales, new DateOnly(2026, 9, 30)));
        Assert.Equal(0, law.FloorPence(Wine, Nation.Wales, new DateOnly(2020, 3, 1)));
        Assert.Equal(0, law.FloorPence(Crisps, Nation.Wales, Today));
    }

    [Fact]
    public void Savings_in_a_mixed_bundle_never_push_the_alcohol_below_its_floor()
    {
        var catalogue = new Catalogue([Wine, Item("FOOD", 500, "f")],
            [new MealDealOffer { Id = "DINE", Name = "DINE", Slots = [Selector.Tag("w"), Selector.Tag("f")], PricePence = 700 }]);
        var priced = Engine().Price(catalogue, Basket(("WINE", 1), ("FOOD", 1)) with { Nation = Nation.Scotland });
        Assert.Equal(700, priced.TotalPence);
        Assert.Equal(611, priced.Units.Single(u => u.Sku == "WINE").PaidPence);
    }

    [Fact]
    public void Basket_offers_never_touch_alcohol()
    {
        var offer = new BasketPercentOffer { Id = "TEN", Name = "TEN", PercentOff = 10 };
        var priced = Engine().Price(new Catalogue([Wine, Item("FOOD", 500, "f")], [offer]), Basket(("WINE", 1), ("FOOD", 1)));
        Assert.Equal(50, priced.SavingPence);
        Assert.Equal(0, priced.Units.Single(u => u.Sku == "WINE").BasketSavingPence);
    }
}
