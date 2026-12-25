using Promotions.Core.Domain;

namespace Promotions.Core.Pricing;

/// <summary>Units the optimiser cannot tell apart: same price, same floor and open to exactly the same offers.</summary>
internal sealed record UnitClass(long PricePence, long FloorPence, IReadOnlyList<int> Units)
{
    public int Count => Units.Count;

    public long RoomPence => Math.Max(0, PricePence - FloorPence);
}

/// <summary>How many of one resource a bundle uses.</summary>
internal readonly record struct Take(int Resource, int Count);

/// <summary>One way to use one offer once.</summary>
/// <param name="Offer">The offer being used.</param>
/// <param name="Takes">Resources used, in ascending order. Classes come first, then usage-limit tokens.</param>
/// <param name="Shares">Saving given to each unit, by class.</param>
/// <param name="SavingPence">Total saving.</param>
internal sealed record Bundle(
    ItemOffer Offer,
    IReadOnlyList<Take> Takes,
    IReadOnlyList<(int Class, long Saving)> Shares,
    long SavingPence);

/// <summary>
/// A basket turned into a packing problem: a stock of interchangeable units, and every bundle that could be cut from it.
/// An offer limited to N uses gets its own pretend resource with a stock of N, so the solver needs no special case.
/// </summary>
internal sealed class PricingProblem
{
    public required IReadOnlyList<Product> Units { get; init; }

    public required IReadOnlyList<UnitClass> Classes { get; init; }

    /// <summary>Stock of every resource: one entry per class, then one per usage limit.</summary>
    public required IReadOnlyList<int> Stock { get; init; }

    public required IReadOnlyList<Bundle> Bundles { get; init; }

    /// <summary>Basket offers the shopper may use.</summary>
    public required IReadOnlyList<BasketOffer> BasketOffers { get; init; }

    /// <summary>Classes whose bundles were cut short by the generation limit.</summary>
    public required IReadOnlySet<int> TruncatedClasses { get; init; }

    /// <summary>Offers that lost at least one bundle to a legal price floor.</summary>
    public required IReadOnlySet<string> FloorBlocked { get; init; }

    public long SubtotalPence => Units.Sum(u => u.PricePence);
}
