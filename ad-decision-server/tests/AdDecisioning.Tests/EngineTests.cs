using AdDecisioning.Domain;

namespace AdDecisioning.Tests;

public class EngineTests
{
    [Fact]
    public void FrequencyCap_StopsALineAfterItsQuota()
    {
        var line = Build.Line("l", cap: new FrequencyCap(2, 60));
        var engine = Build.Engine();
        var placed = Enumerable.Range(0, 4)
            .Select(i => engine.Decide(Build.Request($"r{i}", at: Times.Evening.AddMinutes(i * 5)), [line], $"d{i}"))
            .Select(d => d.Ads.Count)
            .ToList();
        Assert.Equal([1, 1, 0, 0], placed);

        // Outside the 60-minute window the household can see it again.
        Assert.Single(engine.Decide(Build.Request("later", at: Times.Evening.AddMinutes(61)), [line], "d-later").Ads);
    }

    [Fact]
    public void AdLoadCap_ShrinksTheBreak()
    {
        var lines = new[] { Build.Line("a", lengths: [60]), Build.Line("b", category: AdCategory.Finance, lengths: [60]), Build.Line("c", category: AdCategory.Travel, lengths: [30]) };
        var engine = Build.Engine(maxAdSecondsPerHour: 150);
        var first = engine.Decide(Build.Request("r1", pod: 120), lines, "d1");
        Assert.Equal(120, first.PodSecondsFilled);

        var second = engine.Decide(Build.Request("r2", pod: 120, at: Times.Evening.AddMinutes(10)), lines, "d2");
        Assert.Equal(30, second.PodSecondsOffered);
        Assert.True(second.PodSecondsFilled <= 30);
    }

    [Fact]
    public void Trace_GivesOneReasonPerLine()
    {
        var lines = new[]
        {
            Build.Line("win", lengths: [30]),
            Build.Line("burger", category: AdCategory.HfssFood),
            Build.Line("scot", category: AdCategory.Finance, targeting: new Targeting(Regions: ["Scotland"])),
            Build.Line("long", category: AdCategory.Travel, lengths: [90]),
            Build.Line("loser", lengths: [30], cpm: 10),
        };
        var d = Build.Engine().Decide(Build.Request(pod: 60), lines, "d1");
        var reasons = d.Trace.ToDictionary(t => t.LineItemId, t => t.Rejected);
        Assert.Null(reasons["win"]);
        Assert.Equal(Rejection.HfssWatershed, reasons["burger"]);
        Assert.Equal(Rejection.Region, reasons["scot"]);
        Assert.Equal(Rejection.NoCreativeFits, reasons["long"]);
        Assert.Equal(Rejection.LostInOptimiser, reasons["loser"]);
    }

    [Fact]
    public void FirstInBreak_TakesSlotOne()
    {
        var lines = new[] { Build.Line("std", cpm: 9000, lengths: [30]), Build.Line("spon", Tier.Sponsorship, AdCategory.Finance, cpm: 100, lengths: [10], first: true) };
        var d = Build.Engine().Decide(Build.Request(), lines, "d1");
        Assert.Equal("spon", d.Ads[0].LineItemId);
        Assert.Equal(1, d.Ads[0].Slot);
        Assert.Equal("std", d.Ads[1].LineItemId);
    }

    [Fact]
    public void ExhaustedBudget_IsReportedAndNothingIsOverReserved()
    {
        var ledger = new BudgetLedger();
        var line = Build.Line("l", goal: 1);
        ledger.SetCap("l", 1);
        var engine = Build.Engine(ledger);
        Assert.Single(engine.Decide(Build.Request("r1", household: "a"), [line], "d1").Ads);
        var second = engine.Decide(Build.Request("r2", household: "b"), [line], "d2");
        Assert.Empty(second.Ads);
        Assert.Equal(Rejection.BudgetExhausted, second.Trace.Single().Rejected);
    }

    [Fact]
    public void ConcurrentDecisions_RespectCapsAndPolicy()
    {
        var book = Kestrelview.Book(0.05);
        var ledger = new BudgetLedger();
        foreach (var line in book)
        {
            ledger.SetCap(line.Id, line.Tier == Tier.House ? 0 : line.ImpressionGoal);
        }

        var engine = Build.Engine(ledger);
        var requests = Kestrelview.Requests(20_000, seed: 3).ToList();
        var byId = book.ToDictionary(l => l.Id, StringComparer.Ordinal);
        var problems = new System.Collections.Concurrent.ConcurrentBag<string>();
        Parallel.ForEach(requests, new ParallelOptions { MaxDegreeOfParallelism = 8 }, r =>
        {
            foreach (var p in PolicyAuditor.Audit(r, engine.Decide(r, book, "d-" + r.RequestId), byId))
            {
                problems.Add(p);
            }
        });

        Assert.Empty(problems);
        foreach (var line in book.Where(l => l.ImpressionGoal > 0))
        {
            Assert.True(ledger.Committed(line.Id) <= line.ImpressionGoal, line.Id);
        }
    }

    [Fact]
    public void WeekSimulation_ShadowPricesBeatGreedy_WithCleanAudits()
    {
        var book = Kestrelview.Book(0.1);
        var requests = Kestrelview.Requests(20_000, seed: 5).ToList();
        var greedy = Simulator.Run(book, requests, new GreedyPodAssembler(), shadowPrices: false);
        var shadow = Simulator.Run(book, requests, new KnapsackPodAssembler(), shadowPrices: true);

        Assert.Empty(greedy.AuditProblems);
        Assert.Empty(shadow.AuditProblems);
        Assert.Equal(0, shadow.FrequencyViolations);
        Assert.Equal(0, shadow.OverCap);
        Assert.True(shadow.RevenueMillipence > greedy.RevenueMillipence, $"{shadow.RevenuePounds} vs {greedy.RevenuePounds}");
        Assert.True(shadow.GuaranteedDelivery(book) >= 0.99);
    }
}
