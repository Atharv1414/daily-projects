using Mrp.Domain;

namespace Mrp.Tests;

internal static class Build
{
    /// <summary>Monday 7 June 2027: no bank holidays for six weeks, so a 5-day lead time is exactly one bucket.</summary>
    public static readonly DateOnly June = new(2027, 6, 7);

    public static Item Item(string code, decimal onHand = 0, decimal safety = 0, int lead = 5, LotPolicy? lot = null, Sourcing sourcing = Sourcing.Make, decimal cost = 10m) =>
        new(code, code, sourcing, lead, onHand, 0, safety, cost, lot ?? new LotForLot());

    public static PlanningInputs Inputs(IEnumerable<Item> items, IEnumerable<Demand> demands, IEnumerable<ScheduledReceipt>? receipts = null, IEnumerable<BomLine>? bom = null, PlanningSettings? settings = null) =>
        new([.. items], [.. bom ?? []], [.. demands], [.. receipts ?? []], [], [], settings ?? new PlanningSettings(June, 6));

    public static Demand Order(string item, int week, decimal qty, string? id = null, DemandKind kind = DemandKind.SalesOrder) =>
        new(id ?? $"D-{item}-{week}-{qty}", item, June.AddDays((7 * week) + 2), qty, kind);
}

public class CalendarTests
{
    [Theory]
    [InlineData(2024, 3, 31)]
    [InlineData(2025, 4, 20)]
    [InlineData(2026, 4, 5)]
    [InlineData(2027, 3, 28)]
    public void Easter_matches_published_dates(int year, int month, int day) =>
        Assert.Equal(new DateOnly(year, month, day), WorkingCalendar.EasterSunday(year));

    [Fact]
    public void Christmas_and_boxing_day_substitutes_follow_the_weekend_rules()
    {
        var cal = WorkingCalendar.Default;
        Assert.Contains(new DateOnly(2026, 12, 25), cal.Holidays(2026));
        Assert.Contains(new DateOnly(2026, 12, 28), cal.Holidays(2026)); // Boxing Day on a Saturday
        Assert.Contains(new DateOnly(2027, 12, 27), cal.Holidays(2027)); // both on a weekend
        Assert.Contains(new DateOnly(2027, 12, 28), cal.Holidays(2027));
        Assert.Contains(new DateOnly(2027, 5, 31), cal.Holidays(2027)); // spring bank holiday
        Assert.Equal(8, cal.Holidays(2027).Count);
    }

    [Fact]
    public void Lead_time_offsetting_skips_weekends_bank_holidays_and_shutdown()
    {
        // Tuesday 1 June 2027 minus 2 working days: Monday 31 May is a bank holiday, so Thursday 27 May.
        Assert.Equal(new DateOnly(2027, 5, 27), WorkingCalendar.Default.SubtractWorkingDays(new DateOnly(2027, 6, 1), 2));
        var shutdown = DemoData.Calendar();
        Assert.False(shutdown.IsWorkingDay(new DateOnly(2026, 12, 30)));
        Assert.Equal(new DateOnly(2027, 1, 4), shutdown.FirstWorkingDayFrom(new DateOnly(2026, 12, 24)));
        Assert.Equal(new DateOnly(2026, 12, 23), shutdown.SubtractWorkingDays(new DateOnly(2027, 1, 4), 1));
        Assert.Equal(3, shutdown.WorkingDaysBetween(new DateOnly(2026, 12, 21), new DateOnly(2026, 12, 28)));
    }
}

public class LotSizingTests
{
    private static readonly LotContext Context = new([30m, 0m, 25m, 40m], AnnualDemand: 5200m, UnitCost: 20m);

    public static TheoryData<string, decimal, decimal> Cases => new()
    {
        { "L4L", 17, 17 },
        { "FOQ:50", 17, 50 },
        { "FOQ:50", 120, 150 },
        { "POQ:1", 17, 17 },
        { "POQ:3", 17, 47 },        // this bucket plus the next two (30 + 0)
        { "POQ:5", 17, 112 },       // runs past the look-ahead without failing
        { "EOQ:100:0.25", 17, 456 }, // sqrt(2 x 5200 x 100 / 5) = 456.1
        { "EOQ:100:0.25", 900, 900 }, // never less than the shortfall
        { "L4L;min=40", 17, 40 },
        { "L4L;mult=12", 17, 24 },
        { "L4L;min=40;mult=12", 17, 48 },
    };

    [Theory]
    [MemberData(nameof(Cases))]
    public void Policies_size_orders(string policy, decimal net, decimal expected) =>
        Assert.Equal(expected, LotPolicy.Parse(policy).Size(net, Context));

    [Theory]
    [InlineData("L4L")]
    [InlineData("FOQ:25")]
    [InlineData("POQ:4;min=10")]
    [InlineData("EOQ:85:0.25;mult=5")]
    public void Format_round_trips(string text) => Assert.Equal(text, LotPolicy.Parse(text).Format());

    [Theory]
    [InlineData("XYZ")]
    [InlineData("FOQ:0")]
    [InlineData("POQ:0")]
    [InlineData("EOQ:10:0")]
    [InlineData("L4L;max=4")]
    [InlineData("L4L;min=-1")]
    public void Bad_policies_are_rejected(string text) => Assert.ThrowsAny<DomainException>(() => LotPolicy.Parse(text));

    [Fact]
    public void Non_positive_net_is_a_bug_not_an_order() =>
        Assert.Throws<DomainException>(() => new LotForLot().Size(0, Context));
}

public class BomGraphTests
{
    private static readonly string[] Codes = ["PUMP", "MOTOR", "ROTOR", "BEARING", "SET"];

    [Fact]
    public void Cycle_is_reported_with_its_path()
    {
        var ex = Assert.Throws<BomCycleException>(() => new BomGraph(Codes, [new("PUMP", "MOTOR", 1), new("MOTOR", "ROTOR", 1), new("ROTOR", "PUMP", 1)]));
        Assert.Equal(["MOTOR", "ROTOR", "PUMP", "MOTOR"], ex.Cycle); // found from the first item in code order
    }

    [Fact]
    public void Self_reference_and_unknown_items_are_rejected()
    {
        Assert.Throws<BomCycleException>(() => new BomGraph(Codes, [new("PUMP", "PUMP", 1)]));
        Assert.Throws<DomainException>(() => new BomGraph(Codes, [new("PUMP", "GHOST", 1)]));
        Assert.Throws<DomainException>(() => new BomGraph(Codes, [new("PUMP", "MOTOR", 0)]));
        Assert.Throws<DomainException>(() => new BomGraph(Codes, [new("PUMP", "MOTOR", 1, ScrapRate: 1)]));
    }

    [Fact]
    public void Low_level_code_is_the_deepest_use()
    {
        // BEARING is used directly by PUMP (level 1) and by ROTOR (level 3 via SET > PUMP > MOTOR > ROTOR).
        var g = new BomGraph(Codes, [new("SET", "PUMP", 2), new("PUMP", "MOTOR", 1), new("MOTOR", "ROTOR", 1), new("ROTOR", "BEARING", 2), new("PUMP", "BEARING", 1)]);
        Assert.Equal(0, g.LowLevelCode("SET"));
        Assert.Equal(1, g.LowLevelCode("PUMP"));
        Assert.Equal(4, g.LowLevelCode("BEARING"));
        Assert.Equal(["SET", "PUMP", "MOTOR", "ROTOR", "BEARING"], g.PlanningOrder);
        Assert.Equal(new SortedSet<string> { "SET" }, g.EndItemsUsing("BEARING"));
        Assert.Throws<UnknownItemException>(() => g.LowLevelCode("NOPE"));
    }

    [Fact]
    public void Explosion_applies_scrap_and_effectivity()
    {
        var cut = new DateOnly(2027, 2, 1);
        var g = new BomGraph(Codes, [new("PUMP", "MOTOR", 1), new("MOTOR", "ROTOR", 2, ScrapRate: 0.2m), new("MOTOR", "BEARING", 2, EffectiveTo: cut), new("MOTOR", "SET", 1, EffectiveFrom: cut)]);
        var before = g.Explode("PUMP", 10, cut.AddDays(-1));
        Assert.Contains(before, r => r.Component == "ROTOR" && r.ExtendedQuantity == 25m && r.Level == 2);
        Assert.Contains(before, r => r.Component == "BEARING");
        var after = g.Explode("PUMP", 10, cut);
        Assert.DoesNotContain(after, r => r.Component == "BEARING");
        Assert.Contains(after, r => r.Component == "SET");
    }
}
