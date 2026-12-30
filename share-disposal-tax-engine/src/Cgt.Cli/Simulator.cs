using System.Globalization;
using Cgt.Application;
using Cgt.Domain;

namespace Cgt.Cli;

public sealed record Client(string Id, Ledger Ledger, IReadOnlyDictionary<TaxYear, decimal> Incomes);

/// <summary>
/// Made-up investors with ordinary habits: monthly saving into funds at one broker, shares at another, some sales,
/// and a sale each March to use the exempt amount, sometimes bought straight back.
/// </summary>
public sealed class Simulator
{
    private const int Days = 4 * 365;
    private static readonly DateOnly Start = new(2022, 4, 6);
    private static readonly decimal[] IncomeLevels = [9_000m, 18_500m, 27_000m, 36_000m, 52_000m, 88_000m];

    private readonly List<Security> securities = [];
    private readonly List<CorporateAction> actions = [];

    public Simulator(int seed)
    {
        var random = new Random(seed);
        for (var i = 0; i < 14; i++)
        {
            var body = string.Create(CultureInfo.InvariantCulture, $"GB00CGT{i:0000}");
            var isin = body + Isin.CheckDigit(body).ToString(CultureInfo.InvariantCulture);
            var isFund = i < 6;
            var (split, ratio) = i is 7 or 11 ? (400 + (90 * i), i == 7 ? (4, 1) : (1, 5)) : (int.MaxValue, (1, 1));
            var price = isFund ? 1.5 + random.NextDouble() : 3 + (random.NextDouble() * 20);
            var prices = new decimal[Days];
            var (drift, noise) = isFund ? (0.00030, 0.009) : (0.00028, 0.018);
            for (var day = 0; day < Days; day++)
            {
                price *= Math.Exp(drift - (noise * noise / 2) + (noise * Normal(random)));
                price *= day == split ? (double)ratio.Item2 / ratio.Item1 : 1;
                prices[day] = decimal.Round((decimal)price, 4);
            }

            if (split < Days)
            {
                actions.Add(new ShareSplit(isin, Start.AddDays(split), ratio.Item1, ratio.Item2));
            }

            if (isFund)
            {
                for (var day = 180; day < Days; day += 182)
                {
                    actions.Add(new NotionalDistribution(isin, Start.AddDays(day), decimal.Round(prices[day] * 0.011m, 4)));
                }
            }

            securities.Add(new Security(isin, isFund, prices));
        }
    }

    public Client Client(int number)
    {
        var random = new Random(unchecked((number * 7919) + 17));
        var trades = new List<Trade>();
        var held = new Dictionary<(string Broker, string Isin), decimal>();
        string[] brokers = random.NextDouble() < 0.45 ? ["harbourline", "northmoor"] : ["harbourline"];
        var picks = securities.OrderBy(_ => random.Next()).Take(random.Next(2, 6)).ToList();
        var monthly = 100m * random.Next(1, 16);
        var savesMonthly = random.NextDouble() < 0.7;
        var usesAllowance = random.NextDouble() < 0.4;

        foreach (var pick in picks)
        {
            foreach (var broker in brokers)
            {
                Buy(broker, pick, random.Next(0, 250), 1_000m * random.Next(2, 40));
            }
        }

        for (var day = 30; day < Days - 40; day++)
        {
            var date = Start.AddDays(day);
            if (date.DayOfWeek is DayOfWeek.Saturday or DayOfWeek.Sunday)
            {
                continue;
            }

            if (savesMonthly && date.Day == 12)
            {
                Buy(brokers[0], picks[0], day, monthly);
            }

            var pick = picks[random.Next(picks.Count)];
            var broker = brokers[random.Next(brokers.Length)];
            if (random.NextDouble() < 0.006)
            {
                Sell(broker, pick, day, 0.2m + (0.1m * random.Next(0, 9)));
            }

            if (usesAllowance && date is { Month: 3, Day: 20 or 21 } && date.DayOfWeek != DayOfWeek.Monday)
            {
                var raised = Sell(broker, pick, day, 0.5m);
                if (raised > 0 && random.NextDouble() < 0.5)
                {
                    Buy(broker, pick, day + random.Next(1, 25), raised);
                }
            }
        }

        var level = IncomeLevels[random.Next(IncomeLevels.Length)];
        var incomes = Enumerable.Range(0, 5).ToDictionary(i => new TaxYear(2022 + i), i => level + (i * 750m));
        var used = trades.Select(t => t.Security).ToHashSet(StringComparer.Ordinal);
        return new Client(
            string.Create(CultureInfo.InvariantCulture, $"client-{number:00000}"),
            new Ledger([.. trades.OrderBy(t => t.Date)], [.. actions.Where(a => used.Contains(a.Security))]),
            incomes);

        void Buy(string broker, Security security, int day, decimal money)
        {
            var shares = decimal.Round(money / security.Prices[day], security.IsFund ? 3 : 0, MidpointRounding.ToZero);
            if (shares > 0)
            {
                Trade(broker, security, day, TradeKind.Buy, shares);
            }
        }

        decimal Sell(string broker, Security security, int day, decimal part)
        {
            // What the broker holds is worked out from its own trades up to that day, splits included.
            var available = trades
                .Where(t => t.Account == broker && t.Security == security.Isin && t.Date <= Start.AddDays(day))
                .Aggregate(Quantity.Zero, (sum, t) => t.Kind == TradeKind.Sell ? sum - Now(t, day) : sum + Now(t, day))
                .ToDecimal();
            var shares = decimal.Round(available * Math.Min(part, 1m), security.IsFund ? 3 : 0, MidpointRounding.ToZero);

            // Purchases already planned for later must still be coverable, so a sale is skipped if anything was sold after today.
            if (shares <= 0 || trades.Any(t => t.Account == broker && t.Security == security.Isin && t.Kind == TradeKind.Sell && t.Date > Start.AddDays(day)))
            {
                return 0m;
            }

            Trade(broker, security, day, TradeKind.Sell, shares);
            return shares * security.Prices[day];
        }

        Quantity Now(Trade trade, int day) => actions.OfType<ShareSplit>()
            .Where(s => s.Security == trade.Security && s.Date > trade.Date && s.Date <= Start.AddDays(day))
            .Aggregate(trade.Quantity, (q, s) => q * Quantity.Ratio(s.NewShares, s.OldShares));

        void Trade(string broker, Security security, int day, TradeKind kind, decimal shares)
        {
            var quantity = Quantity.From(shares);
            var value = quantity.Times(security.Prices[day]);
            var duty = kind == TradeKind.Buy && !security.IsFund ? decimal.Round(value * 0.005m, 2) : 0m;
            var id = string.Create(CultureInfo.InvariantCulture, $"{broker}/{trades.Count + 1:0000}");
            trades.Add(new Trade(id, broker, Wrapper.General, kind, security.Isin, Start.AddDays(day), quantity, value, Math.Min(value, (security.IsFund ? 0m : 5.95m) + duty)));
        }
    }

    private static double Normal(Random random) =>
        Math.Sqrt(-2 * Math.Log(1 - random.NextDouble())) * Math.Cos(2 * Math.PI * random.NextDouble());

    private sealed record Security(string Isin, bool IsFund, decimal[] Prices);
}
