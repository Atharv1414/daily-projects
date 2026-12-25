using System.Text.Json.Serialization;

namespace Promotions.Core.Domain;

/// <summary>Who may use an offer, where and when. Shared by every kind of offer.</summary>
[JsonPolymorphic(TypeDiscriminatorPropertyName = "kind")]
[JsonDerivedType(typeof(MultiBuyOffer), "multiBuy")]
[JsonDerivedType(typeof(CheapestDiscountedOffer), "cheapestDiscounted")]
[JsonDerivedType(typeof(BuyGetOffer), "buyGet")]
[JsonDerivedType(typeof(MealDealOffer), "mealDeal")]
[JsonDerivedType(typeof(ReducedPriceOffer), "reducedPrice")]
[JsonDerivedType(typeof(SpendAndSaveOffer), "spendAndSave")]
[JsonDerivedType(typeof(BasketPercentOffer), "basketPercent")]
public abstract record Offer
{
    public required string Id { get; init; }

    public required string Name { get; init; }

    /// <summary>First day the offer runs.</summary>
    public DateOnly Starts { get; init; } = DateOnly.MinValue;

    /// <summary>Last day the offer runs, inclusive.</summary>
    public DateOnly Ends { get; init; } = DateOnly.MaxValue;

    /// <summary>Nations where it runs; empty means everywhere.</summary>
    public IReadOnlyList<Nation> Nations { get; init; } = [];

    public bool MembersOnly { get; init; }

    /// <summary>Coupon the shopper must present, if any.</summary>
    public string? Coupon { get; init; }
}

/// <summary>An offer on particular items. A unit can be used by one of these at most.</summary>
public abstract record ItemOffer : Offer
{
    /// <summary>Most times the offer can be used in one basket; null is no limit.</summary>
    public int? MaxPerBasket { get; init; }

    /// <summary>
    /// True when the saving depends on buying more ("3 for 2"), which is what the HFSS rules restrict.
    /// </summary>
    [JsonIgnore]
    public virtual bool IsVolumePrice => false;
}

/// <summary>Any <see cref="Quantity"/> from the pool for a fixed price: "any 3 for £5".</summary>
public sealed record MultiBuyOffer : ItemOffer
{
    public required Selector Pool { get; init; }

    public required int Quantity { get; init; }

    public required long PricePence { get; init; }

    public override bool IsVolumePrice => true;
}

/// <summary>Buy <see cref="Quantity"/> from the pool and the cheapest is reduced: "3 for 2" is 100% off.</summary>
public sealed record CheapestDiscountedOffer : ItemOffer
{
    public required Selector Pool { get; init; }

    public required int Quantity { get; init; }

    public int PercentOff { get; init; } = 100;

    public override bool IsVolumePrice => true;
}

/// <summary>Buy something from one pool, get something from another reduced.</summary>
public sealed record BuyGetOffer : ItemOffer
{
    public required Selector Buy { get; init; }

    public int BuyQuantity { get; init; } = 1;

    public required Selector Get { get; init; }

    public int PercentOff { get; init; } = 100;

    public override bool IsVolumePrice => true;
}

/// <summary>One item from every slot for a fixed price. Meal deals fall outside the HFSS multibuy rules.</summary>
public sealed record MealDealOffer : ItemOffer
{
    public required IReadOnlyList<Selector> Slots { get; init; }

    public required long PricePence { get; init; }
}

/// <summary>A lower price on one item, by percentage or as a fixed price. Used for member prices.</summary>
public sealed record ReducedPriceOffer : ItemOffer
{
    public required Selector Pool { get; init; }

    public int? PercentOff { get; init; }

    public long? PricePence { get; init; }
}

/// <summary>An offer on what is left to pay once the item offers are done. At most one applies.</summary>
public abstract record BasketOffer : Offer
{
    /// <summary>Products that count towards the offer. Null means everything. Alcohol never counts.</summary>
    public Selector? Qualifying { get; init; }

    /// <summary>Qualifying spend needed <em>after</em> item offers.</summary>
    public long MinimumSpendPence { get; init; }

    public bool Counts(Product product)
    {
        ArgumentNullException.ThrowIfNull(product);
        return !product.IsAlcohol && (Qualifying is null || Qualifying.Matches(product));
    }

    /// <summary>What the offer takes off, given qualifying spend after item offers.</summary>
    public abstract long SavingOn(long spendPence);
}

/// <summary>"Spend £40, save £6".</summary>
public sealed record SpendAndSaveOffer : BasketOffer
{
    public required long SavePence { get; init; }

    public override long SavingOn(long spendPence) =>
        spendPence > 0 && spendPence >= MinimumSpendPence ? Math.Min(SavePence, spendPence) : 0;
}

/// <summary>"10% off your shop".</summary>
public sealed record BasketPercentOffer : BasketOffer
{
    public required int PercentOff { get; init; }

    public override long SavingOn(long spendPence) =>
        spendPence > 0 && spendPence >= MinimumSpendPence ? spendPence * PercentOff / 100 : 0;
}
