using System.Diagnostics;
using Mrp.Domain;

var command = args.Length > 0 ? args[0] : "demo";
return command switch
{
    "demo" => Demo(args.Length > 1 ? args[1] : "CP-080-IMP-CAST"),
    "bom" => Bom(args.Length > 1 ? args[1] : "BS-1X"),
    "bench" => Bench(),
    _ => Usage(),
};

static int Usage()
{
    Console.Error.WriteLine("usage: mrp demo [item] | mrp bom [item] | mrp bench");
    return 2;
}

static int Demo(string focus)
{
    var inputs = DemoData.Build();
    var calendar = DemoData.Calendar();
    var engine = new MrpEngine(calendar);
    var result = engine.Run(inputs);
    var capacity = new RoughCutCapacity(calendar).Compute(result, inputs.WorkCentres, inputs.Routings);

    Console.WriteLine($"Forgeworth Pumps MRP, horizon {inputs.Settings.Weeks} weeks from {inputs.Settings.Start:ddd d MMM yyyy}");
    Console.WriteLine($"  items {inputs.Items.Count}, BOM lines {inputs.Bom.Count}, demand lines {inputs.Demands.Count}, open orders {inputs.Receipts.Count}");
    var graph = new BomGraph(inputs.Items.Select(i => i.Code).ToList(), inputs.Bom);
    Console.WriteLine($"  deepest low-level code {graph.MaxLevel}");
    Console.WriteLine();
    Console.WriteLine($"Planned orders: {result.PlannedOrders.Count} worth £{result.PlannedValue:N0}");
    Console.WriteLine($"  works orders {result.PlannedOrders.Count(o => o.Sourcing == Sourcing.Make)}, purchase orders {result.PlannedOrders.Count(o => o.Sourcing == Sourcing.Buy)}");
    Console.WriteLine($"  of which past due for release {result.PlannedOrders.Count(o => o.ReleasePastDue)}");
    Console.WriteLine();
    Console.WriteLine("Action messages:");
    foreach (var group in result.Messages.GroupBy(m => m.Kind))
    {
        Console.WriteLine($"  {group.Key,-20} {group.Count(),4}");
    }

    Console.WriteLine();
    PrintGrid(result.Plans[focus], inputs.Settings, 10);

    Console.WriteLine();
    Console.WriteLine($"Messages for {focus}:");
    foreach (var m in result.Messages.Where(m => m.Item == focus))
    {
        Console.WriteLine($"  {m.Kind,-16} {m.Reference,-22} {m.Quantity,6:0.##}  {m.CurrentDate:dd MMM} -> {m.SuggestedDate:dd MMM}  {m.Text}");
    }

    var order = result.PlannedOrders.FirstOrDefault(o => o.Item == focus);
    if (order is null)
    {
        return 0;
    }

    Console.WriteLine();
    Console.WriteLine($"Pegging for {order.Id} ({order.Quantity:0.##} due {order.ReceiptDate:dd MMM}, release {order.ReleaseDate:dd MMM}):");
    foreach (var chain in result.Trace(order.Id).Take(8))
    {
        Console.WriteLine($"  {string.Join(" -> ", chain.Supplies)} -> {chain.EndSource} {chain.EndDemandId} ({chain.Quantity:0.##})");
    }

    Console.WriteLine();
    Console.WriteLine("Rough-cut capacity, first 8 weeks (load / available hours, * = overloaded):");
    var weeks = capacity.Where(c => c.Bucket < 8).GroupBy(c => c.WorkCentre);
    Console.Write($"  {"centre",-6}");
    for (var w = 0; w < 8; w++)
    {
        Console.Write($" {inputs.Settings.BucketStart(w),12:dd MMM}");
    }

    Console.WriteLine();
    foreach (var wc in weeks)
    {
        Console.Write($"  {wc.Key,-6}");
        foreach (var row in wc)
        {
            Console.Write($" {row.LoadHours,5:0}/{row.AvailableHours,4:0}{(row.Overloaded ? "*" : " ")} ");
        }

        Console.WriteLine();
    }

    return 0;
}

static void PrintGrid(ItemPlan plan, PlanningSettings settings, int weeks)
{
    Console.WriteLine($"Time-phased record: {plan.Item} (low-level code {plan.LowLevelCode}, available {plan.StartingAvailable:0}, safety stock {plan.SafetyStock:0})");
    Console.Write($"  {"week of",-18}");
    for (var w = 0; w < weeks; w++)
    {
        Console.Write($"{settings.BucketStart(w),8:dd MMM}");
    }

    Console.WriteLine();
    Row("gross requirement", plan.Gross);
    Row("scheduled receipts", plan.ScheduledReceipts);
    Row("projected available", plan.ProjectedAvailable);
    Row("net requirement", plan.NetRequirements);
    Row("planned receipt", plan.PlannedReceipts);
    Row("planned release", plan.PlannedReleases);

    void Row(string label, decimal[] values)
    {
        Console.Write($"  {label,-18}");
        for (var w = 0; w < weeks; w++)
        {
            Console.Write(values[w] == 0 && label != "projected available" ? $"{"",8}" : $"{values[w],8:0.#}");
        }

        Console.WriteLine();
    }
}

static int Bom(string item)
{
    var inputs = DemoData.Build();
    var graph = new BomGraph(inputs.Items.Select(i => i.Code).ToList(), inputs.Bom);
    Console.WriteLine($"Indented bill for 1 x {item} on {DemoData.PlanningStart:d MMM yyyy}:");
    foreach (var row in graph.Explode(item, 1, DemoData.PlanningStart))
    {
        var name = new string(' ', (row.Level - 1) * 2) + row.Component;
        Console.WriteLine($"  {name,-30} per {row.QuantityPer,6:0.###}  extended {row.ExtendedQuantity,8:0.###}");
    }

    return 0;
}

static int Bench()
{
    Console.WriteLine("families  items  bom-lines  demands  regenerative-ms  net-change-ms  replanned  speed-up");
    foreach (var families in new[] { 8, 40, 200, 800 })
    {
        var inputs = DemoData.Build(families);
        var engine = new MrpEngine(DemoData.Calendar());
        engine.Run(inputs); // warm-up
        var regen = Time(() => engine.Run(inputs), out var full);

        // One extra customer order for one pump: only that pump's structure needs replanning.
        var target = inputs.Items.First(i => i.Code.StartsWith("SB-040", StringComparison.Ordinal) || i.Code == "CP-050").Code;
        var changed = inputs with
        {
            Demands = [.. inputs.Demands, new Demand("SO-BENCH", target, inputs.Settings.BucketStart(5), 7, DemandKind.SalesOrder)],
        };
        var net = Time(() => engine.Run(changed, full, [target]), out var incremental);
        Console.WriteLine($"{families,8} {inputs.Items.Count,6} {inputs.Bom.Count,10} {inputs.Demands.Count,8} {regen,16:0.0} {net,14:0.0} {incremental.ItemsReplanned,10} {regen / net,9:0.0}x");
    }

    return 0;

    static double Time(Func<MrpResult> run, out MrpResult result)
    {
        const int repeats = 5;
        var best = double.MaxValue;
        result = null!;
        for (var i = 0; i < repeats; i++)
        {
            var sw = Stopwatch.StartNew();
            result = run();
            best = Math.Min(best, sw.Elapsed.TotalMilliseconds);
        }

        return best;
    }
}
