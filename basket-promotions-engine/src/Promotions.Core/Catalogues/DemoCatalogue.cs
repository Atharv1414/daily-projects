using Promotions.Core.Domain;

namespace Promotions.Core.Catalogues;

/// <summary>Range and offers of Larkfield Local, an invented chain of convenience shops.</summary>
public static class DemoCatalogue
{
    public static Catalogue Create() => new(Products(), Offers());

    private static List<Product> Products() =>
    [
        new("SAND-CHK", "Chicken salad sandwich", 375, "lunch", ["main"]),
        new("SAND-EGG", "Egg and cress sandwich", 295, "lunch", ["main"]),
        new("WRAP-FAL", "Falafel wrap", 350, "lunch", ["main"]),
        new("SALAD-PAS", "Tomato pasta salad", 325, "lunch", ["main", "salad"]),
        new("CRISP-SS", "Sea salt crisps 40g", 125, "snacks", ["side", "crisps"], LessHealthy: true),
        new("CRISP-LEN", "Lentil chips 25g", 115, "snacks", ["side", "crisps"]),
        new("FRUIT-MEL", "Melon and grape pot", 175, "produce", ["side", "fruit"]),
        new("FRUIT-APP", "Apple slices", 90, "produce", ["side", "fruit"]),
        new("BAR-CHOC", "Milk chocolate bar", 110, "confectionery", ["side", "chocolate"], LessHealthy: true),
        new("BAR-NUT", "Nut and seed bar", 140, "snacks", ["side"]),
        new("DRK-WAT", "Still water 500ml", 95, "drinks", ["drink", "soft-drink"]),
        new("DRK-COL", "Cola 500ml", 185, "drinks", ["drink", "soft-drink"], LessHealthy: true),
        new("DRK-DIET", "Diet cola 500ml", 175, "drinks", ["drink", "soft-drink"]),
        new("DRK-SMO", "Mango smoothie 250ml", 265, "drinks", ["drink"]),
        new("DRK-LAT", "Iced latte 250ml", 210, "drinks", ["drink"]),
        new("PIZZA-MAR", "Margherita pizza", 450, "chilled", ["pizza"], LessHealthy: true),
        new("PIZZA-VEG", "Roast vegetable pizza", 495, "chilled", ["pizza"]),
        new("GARLIC", "Garlic bread", 160, "chilled", ["pizza-side"]),
        new("SALAD-BAG", "Mixed leaf salad", 130, "produce", ["pizza-side", "salad"]),
        new("ICE-VAN", "Vanilla ice cream 500ml", 420, "frozen", ["dessert"], LessHealthy: true),
        new("YOG-NAT", "Natural yoghurt 500g", 190, "chilled", ["dairy"]),
        new("YOG-BER", "Berry yoghurt 500g", 215, "chilled", ["dairy"]),
        new("MILK-SEMI", "Semi-skimmed milk 2L", 165, "chilled", ["dairy", "essential"]),
        new("BREAD-WHO", "Wholemeal loaf", 145, "bakery", ["essential"]),
        new("BUN-CROSS", "Fruit buns x4", 175, "bakery", ["buns"], LessHealthy: true),
        new("SOUP-TOM", "Tomato soup 400g", 135, "grocery", ["tins"]),
        new("BEANS", "Baked beans 400g", 105, "grocery", ["tins"]),
        new("CHICKPEA", "Chickpeas 400g", 75, "grocery", ["tins"]),
        new("SHAM", "Argan shampoo 300ml", 450, "toiletries", ["hair"]),
        new("COND", "Argan conditioner 300ml", 450, "toiletries", ["hair"]),
        new("PASTE", "Mint toothpaste", 300, "toiletries", ["teeth"]),
        new("WINE-RIO", "Rioja 75cl", 875, "alcohol", ["wine"], AlcoholUnits: 10.1m),
        new("WINE-SAU", "Sauvignon blanc 75cl", 800, "alcohol", ["wine"], AlcoholUnits: 9.4m),
        new("CIDER-4", "Dry cider 4x440ml", 575, "alcohol", ["beer-cider"], AlcoholUnits: 7.9m),
        new("BEER-0", "Alcohol-free lager 4x330ml", 425, "drinks", ["beer-cider"]),
    ];

    private static List<Offer> Offers() =>
    [
        new MealDealOffer
        {
            Id = "MEAL",
            Name = "Lunch deal £4.50",
            Slots = [Selector.Tag("main"), Selector.Tag("side"), Selector.Tag("drink")],
            PricePence = 450,
        },
        new MealDealOffer
        {
            Id = "MEAL-MEMBER",
            Name = "Member lunch deal £3.95",
            Slots = [Selector.Tag("main"), Selector.Tag("side"), Selector.Tag("drink")],
            PricePence = 395,
            MembersOnly = true,
            MaxPerBasket = 1,
        },
        new MultiBuyOffer { Id = "SNACK-3", Name = "Any 3 snacks for £3", Pool = Selector.Tag("side"), Quantity = 3, PricePence = 300 },
        new CheapestDiscountedOffer { Id = "DRINK-342", Name = "3 for 2 on drinks", Pool = Selector.Tag("drink"), Quantity = 3 },
        new MealDealOffer
        {
            Id = "PIZZA-NIGHT",
            Name = "Pizza, side and drink £6",
            Slots = [Selector.Tag("pizza"), Selector.Tag("pizza-side"), Selector.Tag("soft-drink")],
            PricePence = 600,
        },
        new BuyGetOffer
        {
            Id = "PIZZA-SIDE",
            Name = "Buy a pizza, get a side half price",
            Buy = Selector.Tag("pizza"),
            Get = Selector.Tag("pizza-side"),
            PercentOff = 50,
        },
        new CheapestDiscountedOffer
        {
            Id = "HAIR-HALF",
            Name = "Second hair item half price",
            Pool = Selector.Department("toiletries"),
            Quantity = 2,
            PercentOff = 50,
        },
        new MultiBuyOffer { Id = "TINS-4", Name = "Any 4 tins for £3.50", Pool = Selector.Tag("tins"), Quantity = 4, PricePence = 350 },
        new MultiBuyOffer { Id = "YOG-2", Name = "2 yoghurts for £3.50", Pool = Selector.Sku("YOG-NAT", "YOG-BER"), Quantity = 2, PricePence = 350 },
        new MultiBuyOffer { Id = "WINE-2", Name = "2 wines for £12", Pool = Selector.Tag("wine"), Quantity = 2, PricePence = 1200 },
        new ReducedPriceOffer
        {
            Id = "MEM-ESS",
            Name = "Member price on essentials",
            Pool = Selector.Tag("essential"),
            PercentOff = 15,
            MembersOnly = true,
        },
        new ReducedPriceOffer { Id = "SHAM-CUT", Name = "Shampoo now £3.50", Pool = Selector.Sku("SHAM"), PricePence = 350 },
        new SpendAndSaveOffer { Id = "SPEND-20", Name = "£3 off when you spend £20", MinimumSpendPence = 2000, SavePence = 300 },
        new BasketPercentOffer { Id = "STUDENT", Name = "Student 10% off", PercentOff = 10, Coupon = "STUDENT10" },
    ];
}
