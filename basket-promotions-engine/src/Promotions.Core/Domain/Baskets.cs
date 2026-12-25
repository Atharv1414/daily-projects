namespace Promotions.Core.Domain;

public sealed record BasketLine(string Sku, int Quantity);

/// <summary>What the shopper has, and the facts that decide which offers are open to them.</summary>
public sealed record Basket(
    IReadOnlyList<BasketLine> Lines,
    Nation Nation,
    DateOnly Date,
    bool IsMember = false,
    IReadOnlyList<string>? Coupons = null);

/// <summary>Products and offers that were live together. Never edited once published.</summary>
public sealed record Catalogue(IReadOnlyList<Product> Products, IReadOnlyList<Offer> Offers);

/// <summary>One physical item on a receipt, with its share of every saving.</summary>
/// <param name="Position">1-based place on the receipt; a return names items by this.</param>
/// <param name="Bundle">Number shared by the items that earned a saving together, or null.</param>
public sealed record PricedUnit(
    int Position,
    string Sku,
    string Name,
    long ShelfPence,
    long ItemSavingPence,
    long BasketSavingPence,
    string? OfferId,
    int? Bundle)
{
    public long PaidPence => ShelfPence - ItemSavingPence - BasketSavingPence;
}

public sealed record AppliedOffer(string OfferId, string Name, int Times, long SavingPence);

/// <summary>Why an offer did or did not help, in words a till or an app can show.</summary>
public sealed record OfferOutcome(string OfferId, string Name, OfferStatus Status, string Detail);

public enum OfferStatus
{
    Applied,
    NotRunning,
    NotInThisNation,
    MembersOnly,
    CouponNeeded,
    RestrictedByLaw,
    NotEnoughItems,
    BeatenByBetter,
}

/// <summary>The answer for one basket.</summary>
/// <param name="ProvenOptimal">False when a search limit was hit and a cheaper total may exist.</param>
/// <param name="GapPence">Upper bound on how much cheaper it could be; zero when proven.</param>
public sealed record PricedBasket(
    IReadOnlyList<PricedUnit> Units,
    IReadOnlyList<AppliedOffer> Applied,
    IReadOnlyList<OfferOutcome> Outcomes,
    long SubtotalPence,
    long SavingPence,
    bool ProvenOptimal,
    long GapPence)
{
    public long TotalPence => SubtotalPence - SavingPence;
}
