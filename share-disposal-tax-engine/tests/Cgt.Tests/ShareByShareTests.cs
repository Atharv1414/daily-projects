using Cgt.Domain;
using static Cgt.Tests.Given;

namespace Cgt.Tests;

/// <summary>
/// Random histories checked against a slow model that shares no code with the engine: it follows every single share,
/// never rounds, and reads like the rule book.
/// </summary>
public sealed class ShareByShareTests
{
    private static readonly DateOnly Start = new(2023, 1, 1);

    [Fact]
    public void RandomHistories_GiveTheSameGainsAsFollowingEveryShare()
    {
        var thirtyDay = 0;
        for (var seed = 0; seed < 1500; seed++)
        {
            var (trades, split) = History(new Random(seed));
            var result = SecurityMatcher.Match(X, trades, split is null ? [] : [split]);
            var expected = FollowEveryShare(trades, split);

            Assert.Equal(expected.Keys, result.Disposals.Select(d => d.Date));
            foreach (var disposal in result.Disposals)
            {
                // Pennies are rounded once per part; the model does not round, so allow a penny for each rounding so far.
                Assert.True(Math.Abs(expected[disposal.Date] - (double)disposal.Gain) < 0.25, $"seed {seed} on {disposal.Date}: {expected[disposal.Date]} against {disposal.Gain}");
                thirtyDay += disposal.Parts.Count(p => p.Rule == MatchRule.ThirtyDay);
            }
        }

        Assert.True(thirtyDay > 2000, "the histories hardly touch the 30-day rule, so this test proves little");
    }

    [Fact]
    public void NoPennyAndNoShare_IsCreatedOrLost()
    {
        for (var seed = 0; seed < 1500; seed++)
        {
            var (trades, split) = History(new Random(seed));
            var income = new NotionalDistribution(X, Start.AddDays(70), 0.0333m);
            var result = SecurityMatcher.Match(X, trades, split is null ? [income] : [split, income]);

            var spent = trades.Where(t => t.Kind == TradeKind.Buy).Sum(t => t.NetAmount) + result.CostAdjustments;
            Assert.Equal(spent, result.Disposals.Sum(d => d.Cost) + result.Holding.Cost);
            Assert.Equal(trades.Where(t => t.Kind == TradeKind.Sell).Sum(t => t.NetAmount), result.Disposals.Sum(d => d.Proceeds));
            Assert.All(result.Disposals, d => Assert.Equal(d.Quantity, d.Parts.Aggregate(Quantity.Zero, (sum, p) => sum + p.Quantity)));
            Assert.True(result.Holding.Quantity.Sign >= 0 && result.Holding.Cost >= 0);
        }
    }

    [Fact]
    public void TheOrderOfTheFile_DoesNotMatter()
    {
        for (var seed = 0; seed < 200; seed++)
        {
            var random = new Random(seed);
            var (trades, split) = History(random);
            CorporateAction[] actions = split is null ? [] : [split];

            var shuffled = SecurityMatcher.Match(X, trades.OrderBy(_ => random.Next()).ToList(), actions);

            Assert.Equal(SecurityMatcher.Match(X, trades, actions).Disposals.Select(d => (d.Date, d.Gain)), shuffled.Disposals.Select(d => (d.Date, d.Gain)));
        }
    }

    private static (List<Trade> Trades, ShareSplit? Split) History(Random random)
    {
        var trades = new List<Trade>();
        var split = random.Next(3) == 0 ? new ShareSplit(X, Start.AddDays(random.Next(20, 100)), 2, 1) : null;
        var held = 0;
        var hasSplit = false;
        for (var day = 0; day < 140; day += random.Next(1, 12))
        {
            var date = Start.AddDays(day);
            if (split is not null && !hasSplit && date >= split.Date)
            {
                hasSplit = true;
                held *= 2;
            }

            if (held == 0 || random.Next(2) == 0)
            {
                var shares = random.Next(1, 30);
                trades.Add(Buy(date.ToString("yyyy-MM-dd", null), shares, random.Next(100, 9000) / 100m));
                held += shares;
            }

            if (held > 0 && random.Next(2) == 0)
            {
                var shares = random.Next(1, held + 1);
                trades.Add(Sell(date.ToString("yyyy-MM-dd", null), shares, random.Next(100, 9000) / 100m));
                held -= shares;
            }
        }

        return (trades, split);
    }

    private static SortedDictionary<DateOnly, double> FollowEveryShare(List<Trade> trades, ShareSplit? split)
    {
        // One entry per half-share, so that a share bought before a 2-for-1 split is simply two entries.
        var bought = new List<(DateOnly Date, double Cost, bool[] Taken)>();
        var sold = new List<(DateOnly Date, double Price, int?[] MatchedTo)>();
        foreach (var trade in trades)
        {
            var units = (int)trade.Quantity.ToDecimal() * (split is not null && trade.Date < split.Date ? 2 : 1);
            for (var i = 0; i < units; i++)
            {
                if (trade.Kind == TradeKind.Buy)
                {
                    bought.Add((trade.Date, (double)trade.Value / units, [false]));
                }
                else
                {
                    sold.Add((trade.Date, (double)trade.Value / units, [null]));
                }
            }
        }

        for (var pass = 0; pass < 2; pass++)
        {
            foreach (var sale in sold.Where(s => s.MatchedTo[0] is null))
            {
                var index = bought.FindIndex(b => !b.Taken[0] && (pass == 0 ? b.Date == sale.Date : b.Date > sale.Date && b.Date.DayNumber - sale.Date.DayNumber <= 30));
                if (index >= 0)
                {
                    bought[index].Taken[0] = true;
                    sale.MatchedTo[0] = index;
                }
            }
        }

        var gains = new SortedDictionary<DateOnly, double>();
        var (units2, cost) = (0, 0.0);
        foreach (var date in trades.Select(t => t.Date).Distinct().Order())
        {
            foreach (var b in bought.Where(b => b.Date == date && !b.Taken[0]))
            {
                units2++;
                cost += b.Cost;
            }

            var average = units2 == 0 ? 0 : cost / units2;
            foreach (var s in sold.Where(s => s.Date == date))
            {
                var paid = s.MatchedTo[0] is { } index ? bought[index].Cost : average;
                gains[date] = gains.GetValueOrDefault(date) + s.Price - paid;
                if (s.MatchedTo[0] is null)
                {
                    units2--;
                    cost -= average;
                }
            }
        }

        return gains;
    }
}
