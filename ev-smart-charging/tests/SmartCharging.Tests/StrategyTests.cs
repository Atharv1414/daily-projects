using SmartCharging.Domain;

namespace SmartCharging.Tests;

public class StrategyTests
{
    public static TheoryData<string> SafeStrategies => new() { "equal-share", "least-laxity", "optimal" };

    [Theory]
    [MemberData(nameof(SafeStrategies))]
    public void Plan_RandomBusyDays_NeverBreakAnyLimit(string name)
    {
        var strategy = StrategyCatalogue.Find(name);
        for (var seed = 1; seed <= 12; seed++)
        {
            var flex = new[] { new FlexEvent("dno", new DateTimeOffset(2026, 11, 2, 16, 30, 0, TimeSpan.Zero).AddDays(seed % 28), new DateTimeOffset(2026, 11, 2, 18, 30, 0, TimeSpan.Zero).AddDays(seed % 28), 100, 500m) };
            var schedule = strategy.Plan(Build.Day(seed, busy: 1 + (seed % 3), flex));
            Assert.Empty(ScheduleValidator.Check(schedule));
        }
    }

    [Fact]
    public void Uncontrolled_BusyDay_BreaksTheFeederLimit()
    {
        var schedule = new UncontrolledStrategy().Plan(Build.Day(3, busy: 2));
        Assert.Contains(ScheduleValidator.Check(schedule), v => v.Rule is "feeder-capacity" or "site-capacity");
    }

    [Fact]
    public void Optimal_IsNeverWorseThanTheHeuristics()
    {
        for (var seed = 1; seed <= 10; seed++)
        {
            var problem = Build.Day(seed, busy: 2);
            var optimal = ScheduleReport.From(new OptimalFlowStrategy().Plan(problem));
            foreach (var other in new IChargingStrategy[] { new EqualShareStrategy(), new LeastLaxityStrategy() })
            {
                var r = ScheduleReport.From(other.Plan(problem));
                Assert.True(optimal.DeliveredKwh >= r.DeliveredKwh - 0.01, $"seed {seed}: {other.Name} delivered more");
                if (Math.Abs(optimal.DeliveredKwh - r.DeliveredKwh) < 0.01)
                {
                    // Same energy: optimal minimises tariff + carbon, so it cannot pay more than 1p more in tariff alone
                    // unless carbon savings justify it. With no carbon price the tariff bill must not be higher.
                    Assert.True(optimal.CostPounds <= r.CostPounds + 0.01m, $"seed {seed}: {other.Name} was cheaper");
                }
            }
        }
    }

    [Fact]
    public void LeastLaxity_CanStrandEnergy_ThatOptimalDelivers()
    {
        // One kWh per slot of room. The fleet van is served first and grabs the cheap slot 1,
        // leaving nothing for the staff car that can only charge in slot 1.
        var problem = Build.Problem(
            [Build.Session("van", 0, 2, 1, priority: Priority.Fleet), Build.Session("car", 1, 2, 1)],
            prices: [30m, 5m],
            headroom: [2, 2]);

        var greedy = ScheduleReport.From(new LeastLaxityStrategy().Plan(problem));
        var optimal = ScheduleReport.From(new OptimalFlowStrategy().Plan(problem));

        Assert.Equal(1.0, greedy.UnmetKwh);
        Assert.Equal(0.0, optimal.UnmetKwh);
    }

    [Fact]
    public void Optimal_SingleCar_ChargesInTheCheapestSlots()
    {
        var problem = Build.Problem([Build.Session("car", 0, 6, 2)], prices: [30m, 9m, 25m, 4m, 18m, 40m]);
        var s = new OptimalFlowStrategy().Plan(problem);

        Assert.Equal(new long[] { 0, 1000, 0, 1000, 0, 0 }, Enumerable.Range(0, 6).Select(t => s[0, t]).ToArray());
    }

    [Fact]
    public void Optimal_NegativePrices_AreUsedFirst()
    {
        var problem = Build.Problem([Build.Session("car", 0, 4, 1)], prices: [12m, -3.5m, 6m, 6m]);
        var s = new OptimalFlowStrategy().Plan(problem);
        Assert.Equal(1000, s[0, 1]);
    }

    [Fact]
    public void Optimal_CarbonShadowPrice_BreaksTariffTies()
    {
        var problem = Build.Problem([Build.Session("car", 0, 2, 1)], prices: [10m, 10m], carbon: [300, 60], carbonPrice: 5m);
        var s = new OptimalFlowStrategy().Plan(problem);
        Assert.Equal(1000, s[0, 1]);
    }

    [Fact]
    public void Optimal_ScarceCapacity_ServesFloorsBeforeTopUps()
    {
        // Only 2 kWh in total, two cars wanting 2 kWh each with 1 kWh floors: both get their floor.
        var problem = Build.Problem(
            [Build.Session("a", 0, 2, 2, floorKwh: 1), Build.Session("b", 0, 2, 2, floorKwh: 1)],
            headroom: [2, 2]);
        var s = new OptimalFlowStrategy().Plan(problem);
        Assert.Equal(1000, s.DeliveredWh(0));
        Assert.Equal(1000, s.DeliveredWh(1));
    }

    [Fact]
    public void Optimal_ScarceCapacity_PutsFleetTopUpBeforeVisitorTopUp()
    {
        var problem = Build.Problem(
            [Build.Session("visitor", 0, 2, 2, priority: Priority.Visitor), Build.Session("van", 0, 2, 2, priority: Priority.Fleet)],
            prices: [10m, 10m],
            headroom: [2, 2]);
        var s = new OptimalFlowStrategy().Plan(problem);
        Assert.Equal(2000, s.DeliveredWh(1));
        Assert.Equal(0, s.DeliveredWh(0));
    }

    [Theory]
    [InlineData("equal-share")]
    [InlineData("least-laxity")]
    [InlineData("optimal")]
    public void Plan_FeederLimit_BindsEvenWithSiteHeadroom(string name)
    {
        var site = Build.TinySite with { Feeders = [new Feeder("a", 4), new Feeder("b", 1000)] };
        var problem = Build.Problem(
            [Build.Session("x", 0, 1, 5, maxKw: 10), Build.Session("y", 0, 1, 5, maxKw: 10)],
            headroom: [1000],
            site: site);
        var s = StrategyCatalogue.Find(name).Plan(problem);
        Assert.Equal(4.0, s.FeederKw("a", 0), 3);
        Assert.Empty(ScheduleValidator.Check(s));
    }

    [Fact]
    public void EqualShare_IdenticalCars_GetIdenticalPower()
    {
        var problem = Build.Problem(
            [Build.Session("a", 0, 2, 5, maxKw: 10), Build.Session("b", 0, 2, 5, maxKw: 10), Build.Session("c", 0, 2, 5, maxKw: 10)],
            headroom: [9, 9]);
        var s = new EqualShareStrategy().Plan(problem);
        Assert.Equal(s[0, 0], s[1, 0]);
        Assert.Equal(s[1, 0], s[2, 0]);
        Assert.Equal(9.0, s.SiteKw(0), 3);
    }

    [Theory]
    [InlineData("uncontrolled")]
    [InlineData("equal-share")]
    [InlineData("least-laxity")]
    [InlineData("optimal")]
    public void Plan_SessionWithNoWholeSlot_GetsNothingAndDoesNotFail(string name)
    {
        var problem = Build.Problem([Build.Session("blip", 2, 2, 5), Build.Session("late", 3, 9, 1)]);
        var s = StrategyCatalogue.Find(name).Plan(problem);
        Assert.Equal(0, s.DeliveredWh(0));
        Assert.Equal(1000, s.DeliveredWh(1));
    }

    [Fact]
    public void Find_UnknownStrategy_Throws() =>
        Assert.Throws<DomainException>(() => StrategyCatalogue.Find("cheapest-vibes"));
}

public class ModelTests
{
    private static readonly double[] ExpectedHeadroom = [200.0, 50, 50, 200];
    private static readonly bool[] ExpectedFlex = [false, true, true, false];

    public static TheoryData<string, PlanningProblem> BadProblems => new()
    {
        { "twice", Build.Problem([Build.Session("a", 0, 2, 1), Build.Session("a", 0, 2, 1)]) },
        { "floor", Build.Problem([Build.Session("a", 0, 2, 1, floorKwh: 2)]) },
        { "feeder", Build.Problem([Build.Session("a", 0, 2, 1, feeder: "nope")]) },
        { "series", Build.Problem([Build.Session("a", 0, 2, 1)]) with { CarbonGramsPerKwh = [1.0] } },
        { "headroom", Build.Problem([Build.Session("a", 0, 2, 1)], headroom: [5, -1, 5, 5]) },
    };

    [Theory]
    [MemberData(nameof(BadProblems))]
    public void Validate_InconsistentProblem_Throws(string because, PlanningProblem problem)
    {
        Assert.NotEmpty(because);
        Assert.ThrowsAny<Exception>(problem.Validate);
    }

    [Theory]
    [InlineData(0, 0, 0)]
    [InlineData(1, 1, 0)]
    [InlineData(30, 1, 1)]
    [InlineData(31, 2, 1)]
    [InlineData(59, 2, 1)]
    public void Slots_RoundInwards(int minutes, int firstWhole, int end)
    {
        var start = Times.Afternoon.AddMinutes(-10);
        Assert.Equal(firstWhole, Slots.FirstWholeSlot(start, start.AddMinutes(minutes)));
        Assert.Equal(end, Slots.EndSlot(start, start.AddMinutes(minutes)));
    }

    [Fact]
    public void Floor_SnapsToSettlementPeriod() =>
        Assert.Equal(new DateTimeOffset(2026, 12, 7, 15, 0, 0, TimeSpan.Zero), Slots.Floor(Times.Afternoon));

    [Fact]
    public void Headroom_SubtractsBaseLoad_AndAppliesFlexCap()
    {
        var start = new DateTimeOffset(2026, 12, 7, 16, 0, 0, TimeSpan.Zero);
        var flex = new FlexEvent("dno", start.AddMinutes(30), start.AddMinutes(90), 100, 300m);
        var (headroom, flexSlots) = Headroom.Build(Calderbrook.Site, start, [50, 50, 50, 50], [flex]);

        Assert.Equal(ExpectedHeadroom, headroom);
        Assert.Equal(ExpectedFlex, flexSlots);
    }

    [Fact]
    public void SyntheticMarket_IsDeterministic_AndPeaksInTheEvening()
    {
        var noon = new DateTimeOffset(2026, 12, 7, 12, 0, 0, TimeSpan.Zero);
        var a = SyntheticMarket.Prices(noon, 48, 3);
        Assert.Equal(a, SyntheticMarket.Prices(noon, 48, 3));
        var fivePm = a[10];
        var threeAm = a[30];
        Assert.True(fivePm > threeAm + 15m, $"{fivePm} vs {threeAm}");
    }

    [Fact]
    public void Report_CostsAHandWorkedExample()
    {
        var problem = Build.Problem([Build.Session("car", 0, 2, 2)], prices: [10m, 20m], carbon: [100, 200]);
        var s = new Schedule("hand", problem) { [0, 0] = 1000, [0, 1] = 1000 };
        var r = ScheduleReport.From(s);

        Assert.Equal(0.30m, r.CostPounds);
        Assert.Equal(15.00m, r.AveragePencePerKwh);
        Assert.Equal(0.3, r.CarbonKg, 3);
        Assert.Equal(2.0, r.PeakSiteKw);
        Assert.Equal(0, r.UnmetKwh);
    }

    [Fact]
    public void Scenario_IsReproducible_AndHasEveryKindOfDriver()
    {
        var noon = new DateTimeOffset(2026, 12, 7, 12, 0, 0, TimeSpan.Zero);
        var a = Calderbrook.Day(noon, 9);
        Assert.Equal(a, Calderbrook.Day(noon, 9));
        Assert.Contains(a, p => p.Priority == Priority.Fleet);
        Assert.Contains(a, p => p.Priority == Priority.Staff);
        Assert.Contains(a, p => p.Priority == Priority.Visitor);
        Assert.All(a, p => Assert.True(p.DepartsAt > p.PluggedInAt));
    }
}
