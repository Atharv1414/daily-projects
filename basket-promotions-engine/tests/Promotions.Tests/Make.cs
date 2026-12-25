using Promotions.Core.Compliance;
using Promotions.Core.Domain;
using Promotions.Core.Pricing;

namespace Promotions.Tests;

/// <summary>Short ways to build test data.</summary>
internal static class Make
{
    public static readonly DateOnly Today = new(2026, 12, 16);

    public static PricingEngine Engine(SolverLimits? limits = null) => new(PromotionLaw.Current, limits);

    public static Product Item(string sku, long price, params string[] tags) => new(sku, $"Item {sku}", price, "test", tags);

    public static Basket Basket(params (string Sku, int Quantity)[] lines) =>
        new(lines.Select(l => new BasketLine(l.Sku, l.Quantity)).ToList(), Nation.England, Today);

    public static MultiBuyOffer Any(int quantity, long price, string tag = "a", string id = "MULTI") =>
        new() { Id = id, Name = id, Pool = Selector.Tag(tag), Quantity = quantity, PricePence = price };

    public static CheapestDiscountedOffer CheapestFree(int quantity, string tag = "a", string id = "FREE") =>
        new() { Id = id, Name = id, Pool = Selector.Tag(tag), Quantity = quantity };

    public static OfferStatus StatusOf(this PricedBasket basket, string offer) =>
        basket.Outcomes.Single(o => o.OfferId == offer).Status;
}
