using Mrp.Domain;

namespace Mrp.Tests;

public class EngineTests
{
    private static readonly MrpEngine Engine = new();

    /// <summary>The worked example from docs/ARCHITECTURE.md, checked cell by cell.</summary>
    [Fact]
    public void Textbook_record_nets_reschedules_and_offsets()
    {
        var a = Build.Item("A", onHand: 20, safety: 5);
        var demands = new[] { Build.Order("A", 0, 10), Build.Order("A", 1, 15), Build.Order("A", 2, 20), Build.Order("A", 4, 25), Build.Order("A", 5, 10) };
        var receipts = new[] { new ScheduledReceipt("WO-1", "A", Build.June.AddDays(14), 10) };
        var plan = Engine.Run(Build.Inputs([a], demands, receipts)).Plans["A"];

        Assert.Equal([10m, 15, 20, 0, 25, 10], plan.Gross);
        Assert.Equal([0m, 10, 0, 0, 0, 0], plan.ScheduledReceipts);
        Assert.Equal([10m, 5, 5, 5, 5, 5], plan.ProjectedAvailable);
        Assert.Equal([0m, 0, 20, 0, 25, 10], plan.NetRequirements);
        Assert.Equal([0m, 0, 20, 0, 25, 10], plan.PlannedReceipts);
        Assert.Equal([0m, 20, 0, 25, 10, 0], plan.PlannedReleases);
        var message = Assert.Single(plan.Messages);
        Assert.Equal(ExceptionKind.RescheduleIn, message.Kind);
        Assert.Equal(new DateOnly(2027, 6, 14), message.SuggestedDate);
    }

    [Fact]
    public void Outside_the_reschedule_window_a_new_order_is_planned_instead()
    {
        var a = Build.Item("A", onHand: 20, safety: 5);
        var demands = new[] { Build.Order("A", 0, 10), Build.Order("A", 1, 15), Build.Order("A", 2, 20) };
        var receipts = new[] { new ScheduledReceipt("WO-1", "A", Build.June.AddDays(14), 10) };
        var settings = new PlanningSettings(Build.June, 6, RescheduleInWeeks: 0);
        var plan = Engine.Run(Build.Inputs([a], demands, receipts, settings: settings)).Plans["A"];
        Assert.Equal([0m, 10, 10, 0, 0, 0], plan.PlannedReceipts);
        Assert.Equal([0m, 0, 10, 0, 0, 0], plan.ScheduledReceipts);
        Assert.Empty(plan.Messages);
    }

    [Fact]
    public void Early_receipts_are_pushed_out_or_cancelled()
    {
        var a = Build.Item("A", onHand: 50);
        var demands = new[] { Build.Order("A", 3, 60) };
        var receipts = new[] { new ScheduledReceipt("PO-EARLY", "A", Build.June, 20), new ScheduledReceipt("PO-SPARE", "A", Build.June.AddDays(7), 30) };
        var plan = Engine.Run(Build.Inputs([a], demands, receipts)).Plans["A"];
        Assert.Contains(plan.Messages, m => m is { Kind: ExceptionKind.RescheduleOut, Reference: "PO-EARLY" } && m.SuggestedDate == Build.June.AddDays(21));
        Assert.Contains(plan.Messages, m => m is { Kind: ExceptionKind.Cancel, Reference: "PO-SPARE" });
        Assert.All(plan.PlannedReceipts, q => Assert.Equal(0m, q));

        var damped = Engine.Run(Build.Inputs([a], demands, receipts, settings: new PlanningSettings(Build.June, 6, RescheduleOutDampingWeeks: 3))).Plans["A"];
        Assert.DoesNotContain(damped.Messages, m => m.Kind == ExceptionKind.RescheduleOut);
    }

    [Fact]
    public void Parent_releases_become_component_demand_grossed_up_for_scrap()
    {
        var items = new[] { Build.Item("P"), Build.Item("C", sourcing: Sourcing.Buy, lead: 11) };
        var bom = new[] { new BomLine("P", "C", 2, ScrapRate: 0.2m) };
        var result = Engine.Run(Build.Inputs(items, [Build.Order("P", 3, 8)], bom: bom));
        var parent = Assert.Single(result.Plans["P"].PlannedOrders);
        Assert.Equal(2, parent.ReleaseBucket);
        Assert.Equal(20m, result.Plans["C"].Gross[2]); // 8 x 2 / 0.8
        var child = Assert.Single(result.Plans["C"].PlannedOrders);
        Assert.True(child.ReleasePastDue); // an 11-day lead time cannot make week 2 from a week-0 start
        Assert.Contains(result.Messages, m => m.Kind == ExceptionKind.ReleasePastDue && m.Reference == child.Id);
    }

    [Theory]
    [InlineData(true, 30)]
    [InlineData(false, 50)]
    public void Forecast_is_consumed_by_orders_when_enabled(bool consume, decimal expectedGross)
    {
        var demands = new[] { Build.Order("A", 1, 12, "SO-1"), Build.Order("A", 1, 8, "SO-2"), Build.Order("A", 1, 30, "FC-1", DemandKind.Forecast) };
        var settings = new PlanningSettings(Build.June, 6, ForecastConsumption: consume);
        var plan = Engine.Run(Build.Inputs([Build.Item("A")], demands, settings: settings)).Plans["A"];
        Assert.Equal(expectedGross, plan.Gross[1]);
        Assert.Equal(consume ? 10m : 30m, plan.Requirements.Single(r => r.Source == RequirementSource.Forecast).Quantity);
    }

    [Fact]
    public void Demand_beyond_the_horizon_is_flagged_not_planned()
    {
        var plan = Engine.Run(Build.Inputs([Build.Item("A")], [Build.Order("A", 9, 5)])).Plans["A"];
        Assert.Empty(plan.PlannedOrders);
        Assert.Equal(ExceptionKind.DemandBeyondHorizon, Assert.Single(plan.Messages).Kind);
    }

    [Fact]
    public void Bad_inputs_fail_loudly()
    {
        Assert.Throws<DomainException>(() => Engine.Run(Build.Inputs([Build.Item("A")], [Build.Order("B", 1, 5)])));
        Assert.Throws<DomainException>(() => Engine.Run(Build.Inputs([Build.Item("A")], [Build.Order("A", 1, -5)])));
        Assert.Throws<DomainException>(() => Engine.Run(Build.Inputs([Build.Item("A"), Build.Item("A")], [])));
        Assert.Throws<DomainException>(() => Engine.Run(Build.Inputs([Build.Item("A")], [], settings: new PlanningSettings(Build.June, 0))));
    }

    [Fact]
    public void Pegging_traces_a_bought_part_back_to_customer_orders()
    {
        var items = new[] { Build.Item("SET"), Build.Item("PUMP"), Build.Item("BRG", sourcing: Sourcing.Buy) };
        var bom = new[] { new BomLine("SET", "PUMP", 2), new BomLine("PUMP", "BRG", 2) };
        var result = Engine.Run(Build.Inputs(items, [Build.Order("SET", 4, 3, "SO-9")], bom: bom));
        var bearingOrder = Assert.Single(result.Plans["BRG"].PlannedOrders);
        var chain = Assert.Single(result.Trace(bearingOrder.Id));
        Assert.Equal("SO-9", chain.EndDemandId);
        Assert.Equal(3, chain.Supplies.Count);
        Assert.Equal(12m, result.PegsFor(bearingOrder.Id).Sum(p => p.Quantity));
    }

    [Fact]
    public void Demo_plan_balances_in_every_bucket_and_never_breaches_safety_stock()
    {
        var result = new MrpEngine(DemoData.Calendar()).Run(DemoData.Build());
        foreach (var plan in result.Plans.Values)
        {
            var previous = plan.StartingAvailable;
            for (var b = 0; b < plan.Gross.Length; b++)
            {
                Assert.Equal(previous + plan.ScheduledReceipts[b] + plan.PlannedReceipts[b] - plan.Gross[b], plan.ProjectedAvailable[b]);
                Assert.True(plan.ProjectedAvailable[b] >= plan.SafetyStock, $"{plan.Item} week {b} below safety stock");
                previous = plan.ProjectedAvailable[b];
            }

            // Every unit of gross requirement is pegged to some supply.
            Assert.Equal(plan.Requirements.Sum(r => r.Quantity), plan.Pegs.Sum(p => p.Quantity));
            Assert.Equal(plan.PlannedReceipts.Sum(), plan.PlannedReleases.Sum());
        }
    }

    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(3)]
    [InlineData(4)]
    [InlineData(5)]
    public void Net_change_gives_exactly_the_regenerative_plan(int seed)
    {
        var engine = new MrpEngine(DemoData.Calendar());
        var baseline = DemoData.Build(families: 12);
        var before = engine.Run(baseline);

        // Random edits: new orders, a deleted forecast, a stock count and a new open order.
        var rng = new Random(seed);
        var endItems = baseline.Demands.Select(d => d.Item).Distinct().Order(StringComparer.Ordinal).ToList();
        var changedItems = new HashSet<string>(StringComparer.Ordinal);
        var demands = baseline.Demands.ToList();
        for (var i = 0; i < 3; i++)
        {
            var item = endItems[rng.Next(endItems.Count)];
            demands.Add(new Demand($"SO-T{i}", item, baseline.Settings.BucketStart(rng.Next(0, 20)), rng.Next(1, 30), DemandKind.SalesOrder));
            changedItems.Add(item);
        }

        var removed = demands[rng.Next(demands.Count)];
        demands.Remove(removed);
        changedItems.Add(removed.Item);
        var items = baseline.Items.ToList();
        var counted = rng.Next(items.Count);
        items[counted] = items[counted] with { OnHand = items[counted].OnHand + 37 };
        changedItems.Add(items[counted].Code);
        var receipts = baseline.Receipts.Append(new ScheduledReceipt("PO-T", items[^1].Code, baseline.Settings.BucketStart(3), 40)).ToList();
        changedItems.Add(items[^1].Code);

        var changed = baseline with { Demands = demands, Items = items, Receipts = receipts };
        var incremental = engine.Run(changed, before, changedItems);
        var full = engine.Run(changed);

        Assert.Equal(RunMode.NetChange, incremental.Mode);
        Assert.True(incremental.ItemsReplanned < full.ItemsReplanned);
        Assert.Equal(full.PlannedOrders, incremental.PlannedOrders);
        Assert.Equal(full.Messages, incremental.Messages);
        foreach (var (code, plan) in full.Plans)
        {
            Assert.Equal(plan.ProjectedAvailable, incremental.Plans[code].ProjectedAvailable);
        }
    }

    [Fact]
    public void Net_change_falls_back_to_regenerative_when_the_bom_changes()
    {
        var engine = new MrpEngine(DemoData.Calendar());
        var inputs = DemoData.Build();
        var before = engine.Run(inputs);
        var changedBom = inputs with { Bom = [.. inputs.Bom.Select(l => l.Component == "NAMEPLATE" ? l with { QuantityPer = 2 } : l)] };
        var after = engine.Run(changedBom, before, ["CP-050"]);
        Assert.Equal(RunMode.Regenerative, after.Mode);
        Assert.Equal(inputs.Items.Count, after.ItemsReplanned);
    }

    [Fact]
    public void Runs_are_deterministic()
    {
        var engine = new MrpEngine(DemoData.Calendar());
        var a = engine.Run(DemoData.Build());
        var b = engine.Run(DemoData.Build());
        Assert.Equal(a.PlannedOrders, b.PlannedOrders);
        Assert.Equal(a.Messages, b.Messages);
        Assert.Equal(a.PlannedValue, b.PlannedValue);
    }

    [Fact]
    public void Rough_cut_capacity_loads_setup_plus_run_hours_on_the_release_week()
    {
        var item = Build.Item("A", lead: 0);
        var inputs = Build.Inputs([item], [Build.Order("A", 2, 10)]) with
        {
            WorkCentres = [new WorkCentre("ASSY", "Assembly", 8, 0.75m)],
            Routings = [new Operation("A", 10, "ASSY", 1.5m, 0.5m)],
        };
        var calendar = WorkingCalendar.Default;
        var result = new MrpEngine(calendar).Run(inputs);
        var rows = new RoughCutCapacity(calendar).Compute(result, inputs.WorkCentres, inputs.Routings);
        var week2 = rows.Single(r => r.Bucket == 2);
        Assert.Equal(6.5m, week2.LoadHours);
        Assert.Equal(30m, week2.AvailableHours);
        Assert.False(week2.Overloaded);

        var demo = DemoData.Build();
        var demoResult = new MrpEngine(DemoData.Calendar()).Run(demo);
        var christmas = new RoughCutCapacity(DemoData.Calendar()).Compute(demoResult, demo.WorkCentres, demo.Routings);
        Assert.All(christmas.Where(r => r.Bucket == 3), r => Assert.Equal(0m, r.AvailableHours)); // week of 28 Dec: shutdown
    }
}
