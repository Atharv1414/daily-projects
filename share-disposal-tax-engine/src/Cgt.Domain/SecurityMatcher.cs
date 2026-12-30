namespace Cgt.Domain;

/// <summary>
/// Pairs sales with purchases in the order set by TCGA 1992: shares bought the same day (s105), then shares bought in
/// the next 30 days, earliest first (s106A), then the Section 104 pool at average cost.
/// All sums are done in "base" shares, as if no split had ever happened, so a sale before a split and a purchase after
/// it can be compared directly.
/// </summary>
public sealed class SecurityMatcher
{
    public const int WindowDays = 30;

    private readonly string security;
    private readonly List<ShareSplit> splits;
    private readonly List<CorporateAction> adjustments;
    private readonly MatchingRules rules;
    private readonly SortedDictionary<DateOnly, Day> days = [];

    private SecurityMatcher(string security, IEnumerable<CorporateAction> actions, MatchingRules rules)
    {
        this.security = security;
        this.rules = rules;
        var ordered = actions.OrderBy(a => a.Date).ToList();
        splits = [.. ordered.OfType<ShareSplit>()];
        adjustments = [.. ordered.Where(a => a is not ShareSplit)];
    }

    public static SecurityResult Match(
        string security,
        IEnumerable<Trade> trades,
        IEnumerable<CorporateAction> actions,
        MatchingRules? rules = null)
    {
        var matcher = new SecurityMatcher(security, actions, rules ?? MatchingRules.Law);
        foreach (var trade in trades)
        {
            matcher.Add(trade);
        }

        return matcher.Run();
    }

    private void Add(Trade trade)
    {
        if (trade.Quantity.Sign <= 0)
        {
            throw new CgtException($"{trade.Id}: the number of shares must be more than zero.");
        }

        if (trade.NetAmount < 0)
        {
            throw new CgtException($"{trade.Id}: the costs are more than the sale raised.");
        }

        if (!days.TryGetValue(trade.Date, out var day))
        {
            days[trade.Date] = day = new Day(trade.Date);
        }

        var quantity = trade.Quantity / FactorOn(trade.Date);
        var lot = trade.Kind switch
        {
            TradeKind.Buy => day.Bought,
            TradeKind.Sell => day.Sold,
            _ => day.Rights,
        };
        lot.Add(quantity, trade.NetAmount);
    }

    private SecurityResult Run()
    {
        var ordered = days.Values.ToList();
        CheckNeverShort(ordered);

        foreach (var day in ordered.Where(d => d.Sold.Original.Sign > 0))
        {
            Pair(day, day, MatchRule.SameDay);
        }

        if (rules.ThirtyDay)
        {
            PairWithLaterPurchases(ordered);
        }

        var pool = new Lot();
        var adjusted = 0m;
        var held = Quantity.Zero;
        var next = 0;
        foreach (var day in ordered)
        {
            adjusted += Adjust(pool, held, ref next, day.Date);
            pool.Add(day.Bought.Remaining, day.Bought.Amount);
            pool.Add(day.Rights.Remaining, day.Rights.Amount);
            held += day.Bought.Original + day.Rights.Original - day.Sold.Original;

            if (day.Sold.Remaining.Sign > 0)
            {
                var quantity = day.Sold.Remaining;
                var cost = pool.Take(quantity);
                day.Parts.Add(new MatchedPart(MatchRule.Pool, quantity * FactorOn(day.Date), null, day.Sold.Take(quantity), cost));
            }
        }

        adjusted += Adjust(pool, held, ref next, DateOnly.MaxValue);

        var disposals = ordered
            .Where(d => d.Parts.Count > 0)
            .Select(d => new Disposal(security, d.Date, d.Sold.Original * FactorOn(d.Date), d.Parts.Sum(p => p.Proceeds), d.Parts))
            .ToList();
        return new SecurityResult(security, disposals, new Holding(security, pool.Remaining * FactorOn(DateOnly.MaxValue), pool.Amount), adjusted);
    }

    /// <summary>
    /// A sale can look covered by a later purchase under the 30-day rule while the shares were never there to sell.
    /// The law has an answer for short sales, but in a private investor's history a negative balance means a missing record.
    /// </summary>
    private void CheckNeverShort(List<Day> ordered)
    {
        var held = Quantity.Zero;
        foreach (var day in ordered)
        {
            held += day.Bought.Original + day.Rights.Original - day.Sold.Original;
            if (held.Sign < 0)
            {
                throw new ShortPositionException(security, day.Date, (Quantity.Zero - held) * FactorOn(day.Date));
            }
        }
    }

    /// <summary>Earlier sales choose first, and each takes the earliest purchase still free.</summary>
    private void PairWithLaterPurchases(List<Day> ordered)
    {
        for (var i = 0; i < ordered.Count; i++)
        {
            var sale = ordered[i];
            var last = sale.Date.AddDays(WindowDays);
            for (var j = i + 1; j < ordered.Count && sale.Sold.Remaining.Sign > 0 && ordered[j].Date <= last; j++)
            {
                Pair(sale, ordered[j], MatchRule.ThirtyDay);
            }
        }
    }

    private void Pair(Day sale, Day purchase, MatchRule rule)
    {
        var quantity = Quantity.Min(sale.Sold.Remaining, purchase.Bought.Remaining);
        if (quantity.Sign > 0)
        {
            sale.Parts.Add(new MatchedPart(
                rule,
                quantity * FactorOn(sale.Date),
                purchase.Date,
                sale.Sold.Take(quantity),
                purchase.Bought.Take(quantity)));
        }
    }

    /// <summary>Distributions are paid on shares really held that morning, which can be fewer than the pool contains.</summary>
    private decimal Adjust(Lot pool, Quantity held, ref int next, DateOnly upTo)
    {
        var total = 0m;
        for (; next < adjustments.Count && adjustments[next].Date <= upTo; next++)
        {
            var action = adjustments[next];
            if (held.Sign <= 0)
            {
                continue;
            }

            var shares = held * FactorOn(action.Date);
            switch (action)
            {
                case NotionalDistribution distribution when rules.Distributions:
                    total += pool.AdjustCost(shares.Times(distribution.PerShare));
                    break;
                case CapitalReturn capital:
                    var amount = shares.Times(capital.PerShare);
                    if (amount > pool.Amount)
                    {
                        throw new CgtException($"{security}: the return of capital on {action.Date:yyyy-MM-dd} is more than the shares cost. That is a part disposal and needs a person to work it out.");
                    }

                    total += pool.AdjustCost(-amount);
                    break;
                default:
                    break;
            }
        }

        return total;
    }

    /// <summary>How many shares on this day came from each base share.</summary>
    private Quantity FactorOn(DateOnly date)
    {
        var factor = Quantity.One;
        foreach (var split in splits)
        {
            if (split.Date > date)
            {
                break;
            }

            factor *= Quantity.Ratio(split.NewShares, split.OldShares);
        }

        return factor;
    }

    private sealed class Day(DateOnly date)
    {
        public DateOnly Date { get; } = date;

        public Lot Bought { get; } = new();

        public Lot Rights { get; } = new();

        public Lot Sold { get; } = new();

        public List<MatchedPart> Parts { get; } = [];
    }

    /// <summary>Shares and money that leave together. The last share out takes the last penny, so nothing is created or lost.</summary>
    private sealed class Lot
    {
        public Quantity Original { get; private set; }

        public Quantity Remaining { get; private set; }

        public decimal Amount { get; private set; }

        public void Add(Quantity quantity, decimal amount)
        {
            Original += quantity;
            Remaining += quantity;
            Amount += amount;
        }

        public decimal Take(Quantity quantity)
        {
            var amount = Quantity.Apportion(Amount, quantity, Remaining);
            Remaining -= quantity;
            Amount -= amount;
            return amount;
        }

        public decimal AdjustCost(decimal amount)
        {
            Amount += amount;
            return amount;
        }
    }
}
