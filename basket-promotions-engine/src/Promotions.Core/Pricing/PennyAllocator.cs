namespace Promotions.Core.Pricing;

/// <summary>
/// Splits a whole number of pence between items in proportion to their weights, so the parts always add up to the
/// total and no item is ever given more than its cap. Deterministic: ties go to the earlier item.
/// </summary>
public static class PennyAllocator
{
    public static long[] Allocate(long amount, IReadOnlyList<long> weights, IReadOnlyList<long> caps)
    {
        ArgumentNullException.ThrowIfNull(weights);
        ArgumentNullException.ThrowIfNull(caps);
        ArgumentOutOfRangeException.ThrowIfNegative(amount);
        if (weights.Count != caps.Count)
        {
            throw new ArgumentException("Weights and caps must be the same length.", nameof(caps));
        }

        if (caps.Sum() < amount)
        {
            throw new ArgumentException("The caps leave no room for the whole amount.", nameof(amount));
        }

        var shares = new long[weights.Count];
        var open = Enumerable.Range(0, weights.Count).Where(i => caps[i] > 0).ToList();
        var left = amount;
        while (left > 0)
        {
            var totalWeight = open.Sum(i => weights[i]);
            if (totalWeight == 0)
            {
                // Only weightless items still have room: fill them in order.
                foreach (var i in open)
                {
                    var given = Math.Min(left, caps[i] - shares[i]);
                    shares[i] += given;
                    left -= given;
                }

                break;
            }

            // Anything whose fair share reaches its cap is filled and removed, then the rest is shared again.
            var pot = left;
            var full = open.Where(i => (Int128)pot * weights[i] >= (Int128)(caps[i] - shares[i]) * totalWeight).ToList();
            if (full.Count > 0)
            {
                foreach (var i in full)
                {
                    var given = Math.Min(left, caps[i] - shares[i]);
                    shares[i] += given;
                    left -= given;
                }

                open.RemoveAll(full.Contains);
                continue;
            }

            foreach (var i in open)
            {
                var given = (long)((Int128)pot * weights[i] / totalWeight);
                shares[i] += given;
                left -= given;
            }

            // Fewer pence remain than items, and every item is still below its cap: largest remainder first.
            foreach (var i in open.OrderByDescending(i => (long)((Int128)pot * weights[i] % totalWeight)).ThenBy(i => i))
            {
                if (left == 0)
                {
                    break;
                }

                shares[i]++;
                left--;
            }
        }

        return shares;
    }
}
