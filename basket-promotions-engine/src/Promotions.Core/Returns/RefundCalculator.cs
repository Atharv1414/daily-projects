using Promotions.Core.Domain;
using Promotions.Core.Pricing;

namespace Promotions.Core.Returns;

public enum ReturnReason
{
    /// <summary>The goods are fine. The refund must not leave the shopper with an offer they no longer qualify for.</summary>
    ChangedMind,

    /// <summary>The goods are faulty. The shopper gets back what they paid for them, whatever that does to the offer.</summary>
    Faulty,
}

/// <param name="RefundPence">Amount to pay back now.</param>
/// <param name="PaidShareNowPence">What the items cost on the receipt, for comparison.</param>
/// <param name="KeptValuePence">What the kept items would have cost on their own that day; null for faulty goods.</param>
public sealed record Refund(long RefundPence, long PaidShareNowPence, long? KeptValuePence);

/// <summary>Works out what to pay back when some of a receipt is returned.</summary>
/// <remarks>
/// For a change of mind, the kept items are priced again with the offers of the day of sale, and the shopper is refunded
/// down to that price. It stops the well-known trick of buying "3 for 2" and returning the two that were paid for.
/// Whatever the order of returns, the total paid back never exceeds what was paid, and bringing everything back returns
/// every penny.
/// </remarks>
public sealed class RefundCalculator(PricingEngine engine)
{
    /// <param name="catalogue">Catalogue version used for the sale.</param>
    /// <param name="basket">The original basket.</param>
    /// <param name="receipt">The original receipt.</param>
    /// <param name="returnedBefore">Positions already returned.</param>
    /// <param name="refundedBeforePence">Total already refunded.</param>
    /// <param name="returning">Positions coming back now.</param>
    /// <param name="reason">Why.</param>
    public Refund Calculate(
        Catalogue catalogue,
        Basket basket,
        PricedBasket receipt,
        IReadOnlySet<int> returnedBefore,
        long refundedBeforePence,
        IReadOnlySet<int> returning,
        ReturnReason reason)
    {
        ArgumentNullException.ThrowIfNull(catalogue);
        ArgumentNullException.ThrowIfNull(basket);
        ArgumentNullException.ThrowIfNull(receipt);
        ArgumentNullException.ThrowIfNull(returnedBefore);
        ArgumentNullException.ThrowIfNull(returning);
        if (returning.Count == 0)
        {
            throw new PromotionException("Choose at least one item to return.");
        }

        foreach (var position in returning)
        {
            if (position < 1 || position > receipt.Units.Count)
            {
                throw new PromotionException($"The receipt has no item {position}.");
            }

            if (returnedBefore.Contains(position))
            {
                throw new PromotionException($"Item {position} has already been returned.");
            }
        }

        var left = receipt.TotalPence - refundedBeforePence;
        var share = receipt.Units.Where(u => returning.Contains(u.Position)).Sum(u => u.PaidPence);
        var kept = receipt.Units.Where(u => !returning.Contains(u.Position) && !returnedBefore.Contains(u.Position)).ToList();
        if (kept.Count == 0)
        {
            return new Refund(left, share, 0);
        }

        if (reason == ReturnReason.Faulty)
        {
            return new Refund(Math.Min(share, left), share, null);
        }

        var lines = kept.GroupBy(u => u.Sku).Select(g => new BasketLine(g.Key, g.Count())).ToList();
        var keptValue = engine.Price(catalogue, basket with { Lines = lines }).TotalPence;
        return new Refund(Math.Clamp(left - keptValue, 0, left), share, keptValue);
    }
}
