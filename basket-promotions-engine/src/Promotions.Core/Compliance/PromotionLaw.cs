using Promotions.Core.Domain;

namespace Promotions.Core.Compliance;

/// <summary>
/// The two UK rules that change what an offer may do. Dates are data, not code paths, so a change in the law is a
/// change to a table.
/// </summary>
/// <remarks>A simplified model for a portfolio project: it leaves out small-shop exemptions and transition stock.</remarks>
public sealed class PromotionLaw
{
    /// <summary>First day on which HFSS products may not be sold with a multibuy, by nation.</summary>
    private readonly Dictionary<Nation, DateOnly> _lessHealthyFrom;

    /// <summary>Minimum price per unit of alcohol, by nation, newest first.</summary>
    private readonly Dictionary<Nation, (DateOnly From, long PencePerUnit)[]> _minimumUnitPrice;

    public PromotionLaw(
        Dictionary<Nation, DateOnly> lessHealthyFrom,
        Dictionary<Nation, (DateOnly From, long PencePerUnit)[]> minimumUnitPrice)
    {
        ArgumentNullException.ThrowIfNull(lessHealthyFrom);
        ArgumentNullException.ThrowIfNull(minimumUnitPrice);
        _lessHealthyFrom = lessHealthyFrom;
        _minimumUnitPrice = minimumUnitPrice;
    }

    /// <summary>The rules as they stood in December 2026.</summary>
    public static PromotionLaw Current { get; } = new(
        new Dictionary<Nation, DateOnly>
        {
            [Nation.England] = new(2025, 10, 1),
            [Nation.Wales] = new(2026, 3, 26),
            [Nation.Scotland] = new(2026, 10, 1),
        },
        new Dictionary<Nation, (DateOnly, long)[]>
        {
            [Nation.Scotland] = [(new(2024, 9, 30), 65), (new(2018, 5, 1), 50)],
            [Nation.Wales] = [(new(2026, 10, 1), 65), (new(2020, 3, 2), 50)],
        });

    /// <summary>True when this product must be left out of this offer.</summary>
    public bool Bars(ItemOffer offer, Product product, Nation nation, DateOnly date)
    {
        ArgumentNullException.ThrowIfNull(offer);
        ArgumentNullException.ThrowIfNull(product);
        return offer.IsVolumePrice
            && product.LessHealthy
            && _lessHealthyFrom.TryGetValue(nation, out var from)
            && date >= from;
    }

    /// <summary>The lowest price the product may be sold at.</summary>
    public long FloorPence(Product product, Nation nation, DateOnly date)
    {
        ArgumentNullException.ThrowIfNull(product);
        if (!product.IsAlcohol || !_minimumUnitPrice.TryGetValue(nation, out var steps))
        {
            return 0;
        }

        var rate = steps.Where(s => date >= s.From).Select(s => s.PencePerUnit).FirstOrDefault();
        return (long)Math.Ceiling(product.AlcoholUnits * rate);
    }
}
