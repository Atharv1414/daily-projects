using System.Numerics;

namespace Cgt.Domain;

/// <summary>What one more trade would do.</summary>
public sealed record WhatIf(
    decimal GainBefore,
    decimal GainAfter,
    TaxRange TaxBefore,
    TaxRange TaxAfter,
    IReadOnlyList<Disposal> ChangedDisposals);

/// <summary>Answers "what if" by running the real calculation twice. There is no second, simpler version of the rules to drift.</summary>
public static class SalePlanner
{
    public static WhatIf Try(Ledger ledger, IReadOnlyDictionary<TaxYear, decimal> incomes, Trade proposed)
    {
        var before = Statement.For(ledger, incomes);
        var after = Statement.For(ledger.With(proposed), incomes);
        var old = before.Disposals.ToDictionary(d => (d.Security, d.Date), d => d.Gain);
        var changed = after.Disposals.Where(d => !old.TryGetValue((d.Security, d.Date), out var gain) || gain != d.Gain).ToList();

        // A purchase can reach back over 5 April into a year that looked finished, so report every year it touches.
        return new WhatIf(before.Disposals.Sum(d => d.Gain), after.Disposals.Sum(d => d.Gain), Total(before), Total(after), changed);

        static TaxRange Total(Statement statement) => new(statement.Years.Sum(y => y.Tax.Lowest), statement.Years.Sum(y => y.Tax.Highest));
    }

    /// <summary>The most whole shares that can be sold on a day while keeping the gain on that sale within a limit.</summary>
    public static BigInteger MostSharesWithin(Ledger ledger, string security, DateOnly date, decimal price, decimal gainLimit)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(gainLimit);
        var upToDate = ledger.AsAt(date);
        var trades = upToDate.Trades.Where(t => t.Wrapper == Wrapper.General && t.Security == security).ToList();
        if (trades.Any(t => t.Kind == TradeKind.Sell && t.Date == date))
        {
            throw new CgtException($"There is already a sale of {security} on {date:yyyy-MM-dd}. Sales on one day count as one, so plan them together.");
        }

        var held = SecurityMatcher.Match(security, trades, upToDate.Actions.Where(a => a.Security == security)).Holding.Quantity.Floor();
        var boughtToday = trades.Where(t => t.Kind == TradeKind.Buy && t.Date == date).Aggregate(Quantity.Zero, (sum, t) => sum + t.Quantity).Floor();

        // The gain is a straight line up to the shares bought today and another straight line after them,
        // so each stretch either rises or falls all the way and can be searched by halving.
        var bend = BigInteger.Min(held, boughtToday);
        return Search(bend, held) ?? Search(BigInteger.Zero, bend) ?? BigInteger.Zero;

        BigInteger? Search(BigInteger low, BigInteger high)
        {
            if (Fits(high))
            {
                return high;
            }

            if (!Fits(low))
            {
                return null;
            }

            while (high - low > 1)
            {
                var middle = (low + high) / 2;
                if (Fits(middle))
                {
                    low = middle;
                }
                else
                {
                    high = middle;
                }
            }

            return low;
        }

        bool Fits(BigInteger shares)
        {
            if (shares.IsZero)
            {
                return true;
            }

            var quantity = Quantity.From((decimal)shares);
            var sale = new Trade("plan", "plan", Wrapper.General, TradeKind.Sell, security, date, quantity, quantity.Times(price), 0m);
            var result = SecurityMatcher.Match(security, [.. trades, sale], upToDate.Actions.Where(a => a.Security == security));
            return result.Disposals.Single(d => d.Date == date).Gain <= gainLimit;
        }
    }
}
