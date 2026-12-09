using Mrp.Application;
using Mrp.Application.Persistence;
using Mrp.Application.Services;
using Mrp.Domain;

namespace Mrp.Tests;

public class StoreAndServiceTests
{
    [Fact]
    public async Task Migrations_are_idempotent_and_the_seed_round_trips()
    {
        await using var db = await TestDb.CreateAsync();
        var database = (Database)db.Provider.GetService(typeof(Database))!;
        Assert.Equal(0, await database.MigrateAsync());
        var (loaded, version) = await db.Store.LoadAsync(db.Planning.Settings);
        var original = DemoData.Build();
        Assert.Equal(original.Items.OrderBy(i => i.Code, StringComparer.Ordinal), loaded.Items.OrderBy(i => i.Code, StringComparer.Ordinal));
        Assert.Equal(original.Bom.Count, loaded.Bom.Count);
        Assert.Equal(original.Demands.Count, loaded.Demands.Count);
        Assert.True(version > 0); // the seed itself went through the change-log triggers

        // Planning from the database gives the same plan as planning from memory.
        var fromDb = new MrpEngine(DemoData.Calendar()).Run(loaded);
        var fromMemory = new MrpEngine(DemoData.Calendar()).Run(original);
        Assert.Equal(fromMemory.PlannedValue, fromDb.PlannedValue);
        Assert.Equal(fromMemory.PlannedOrders.Count, fromDb.PlannedOrders.Count);
    }

    [Fact]
    public async Task Change_log_triggers_record_demand_stock_and_supply_changes()
    {
        await using var db = await TestDb.CreateAsync();
        var since = await db.Store.InputVersionAsync();
        await db.Demands.AddAsync(new NewDemand("SO-9001", "CP-100", DemoData.PlanningStart.AddDays(10), 4, DemandKind.SalesOrder));
        await db.Demands.SetStockAsync("BRG-6305", 75);
        await db.Demands.DeleteAsync("FC-SEAL-KIT-W04");
        Assert.Equal(["BRG-6305", "CP-100", "SEAL-KIT"], await db.Store.ChangedItemsAsync(since));
    }

    [Fact]
    public async Task Net_change_run_replans_only_what_changed_and_matches_a_full_run()
    {
        await using var db = await TestDb.CreateAsync();
        var first = await db.Planning.RunAsync(RunMode.NetChange); // nothing to compare with yet: becomes regenerative
        Assert.Equal(RunMode.Regenerative, first.Mode);
        await db.Demands.AddAsync(new NewDemand("SO-9002", "SB-040", DemoData.PlanningStart.AddDays(30), 6, DemandKind.SalesOrder));

        var net = await db.Planning.RunAsync(RunMode.NetChange);
        Assert.Equal(RunMode.NetChange, net.Mode);
        Assert.InRange(net.ItemsReplanned, 1, first.ItemsReplanned / 2);
        var netOrders = db.Planning.Latest(net.Id).Result.PlannedOrders;

        var full = await db.Planning.RunAsync(RunMode.Regenerative);
        Assert.Equal(db.Planning.Latest(full.Id).Result.PlannedOrders, netOrders);
        Assert.Equal(full.PlannedValue, net.PlannedValue);
        Assert.Throws<NotFoundException>(() => db.Planning.Record(net.Id, "SB-040"));
    }

    [Fact]
    public async Task Firming_creates_supply_and_refuses_stale_or_repeated_requests()
    {
        await using var db = await TestDb.CreateAsync();
        var run = await db.Planning.RunAsync(RunMode.Regenerative);
        var orders = await db.Store.PlannedOrdersAsync(run.Id, "CP-150", null, null, 0, 10);

        var firmed = await db.Store.FirmAsync(run.Id, orders[0].Id);
        Assert.Equal("Firmed", firmed.Status);
        Assert.StartsWith("WO-F", firmed.FirmedAs, StringComparison.Ordinal);
        await db.Store.FirmAsync(run.Id, orders[1].Id); // firming is consistent with the plan, so a second one is fine
        await Assert.ThrowsAsync<ConflictException>(() => db.Store.FirmAsync(run.Id, orders[0].Id));
        await Assert.ThrowsAsync<NotFoundException>(() => db.Store.FirmAsync(run.Id, "PL-NOPE-00"));

        await db.Demands.AddAsync(new NewDemand("SO-9003", "CP-150", DemoData.PlanningStart.AddDays(20), 2, DemandKind.SalesOrder));
        await Assert.ThrowsAsync<ConflictException>(() => db.Store.FirmAsync(run.Id, orders[2].Id));

        // After replanning, the firmed works orders are scheduled receipts and the plan no longer proposes them.
        var next = await db.Planning.RunAsync(RunMode.NetChange);
        var plan = db.Planning.Record(next.Id, "CP-150");
        Assert.Contains(plan.Receipts, r => r.Receipt.Id == firmed.FirmedAs);
        await Assert.ThrowsAsync<ConflictException>(() => db.Store.FirmAsync(run.Id, orders[2].Id));
    }

    [Fact]
    public async Task Demand_validation_reports_every_bad_field()
    {
        await using var db = await TestDb.CreateAsync();
        var ex = await Assert.ThrowsAsync<ValidationException>(() => db.Demands.AddAsync(new NewDemand("bad id!", "NOPE", null, -3, null)));
        Assert.Equal(["due", "id", "item", "kind", "quantity"], ex.Errors.Keys.Order(StringComparer.Ordinal));
        await Assert.ThrowsAsync<ValidationException>(() => db.Demands.AddAsync(new NewDemand("SO-1", "CP-050", DemoData.PlanningStart, 1.23456m, DemandKind.SalesOrder)));
        await Assert.ThrowsAsync<ConflictException>(() => db.Demands.AddAsync(new NewDemand("SO-7100", "CP-050", DemoData.PlanningStart, 1, DemandKind.SalesOrder)));
        await Assert.ThrowsAsync<NotFoundException>(() => db.Demands.DeleteAsync("SO-NOPE"));
        await Assert.ThrowsAsync<ValidationException>(() => db.Demands.SetStockAsync("CP-050", -1));
    }

    [Fact]
    public async Task Concurrent_run_requests_are_serialised()
    {
        await using var db = await TestDb.CreateAsync(weeks: 12);
        var runs = await Task.WhenAll(Enumerable.Range(0, 4).Select(_ => db.Planning.RunAsync(RunMode.Regenerative)));
        Assert.Equal(4, runs.Select(r => r.Id).Distinct().Count());
        Assert.Single(runs.Select(r => r.PlannedValue).Distinct());
        Assert.Equal(4, (await db.Store.RunsAsync(null, 10)).Count);
    }
}
