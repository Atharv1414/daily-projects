namespace Mrp.Domain;

/// <summary>
/// Forgeworth Pumps, a fictional UK maker of centrifugal pumps, submersible pumps and booster sets.
/// Seeded and deterministic. <c>families</c> scales the product range for benchmarks: each family
/// adds a pump with motor, impeller, volute and baseplate sub-assemblies on top of a shared pool of
/// bought-in parts (bearings, seals, fasteners), so commonality and low-level codes stay realistic.
/// </summary>
public static class DemoData
{
    /// <summary>Monday 7 December 2026: the horizon runs through Christmas, the shutdown and two bank holidays.</summary>
    public static readonly DateOnly PlanningStart = new(2026, 12, 7);

    private static readonly string[] Models = ["CP-050", "CP-080", "CP-100", "CP-150", "SB-040", "SB-065", "CP-200", "SB-100"];

    /// <summary>Christmas close-down: 24 December to 1 January (bank holidays fall inside it anyway).</summary>
    public static WorkingCalendar Calendar() =>
        new(Enumerable.Range(0, 9).Select(i => new DateOnly(2026, 12, 24).AddDays(i)));

    public static PlanningInputs Build(int families = 8, int weeks = 26, int seed = 42)
    {
        ArgumentOutOfRangeException.ThrowIfLessThan(families, 1);
        var rng = new Random(seed);
        var items = new Dictionary<string, Item>(StringComparer.Ordinal);
        var bom = new List<BomLine>();
        var routings = new List<Operation>();

        void Add(string code, string description, Sourcing sourcing, int lead, decimal cost, LotPolicy lot, decimal safety = 0, decimal onHand = -1)
        {
            if (items.ContainsKey(code))
            {
                return;
            }

            var stock = onHand >= 0 ? onHand : Math.Round((decimal)(rng.NextDouble() * 60), 0);
            var allocated = sourcing == Sourcing.Buy ? Math.Round(stock * (decimal)(rng.NextDouble() * 0.2), 0) : 0;
            items[code] = new Item(code, description, sourcing, lead, stock, allocated, safety, cost, lot);
        }

        void Uses(string parent, string component, decimal qty, decimal scrap = 0, DateOnly? from = null, DateOnly? to = null) =>
            bom.Add(new BomLine(parent, component, qty, scrap, from, to));

        void Route(string item, string wc, decimal setup, decimal run, int seq = 10) =>
            routings.Add(new Operation(item, seq, wc, setup, run));

        // Shared bought-in parts (high commonality, low cost, pack-size lot rules).
        Add("BRG-6204", "Deep-groove ball bearing 6204-2RS", Sourcing.Buy, 10, 3.85m, new FixedOrderQuantity(200), safety: 60, onHand: 340);
        Add("BRG-6305", "Deep-groove ball bearing 6305-2RS", Sourcing.Buy, 10, 7.40m, new FixedOrderQuantity(100), safety: 30, onHand: 120);
        Add("MECH-SEAL", "Mechanical seal, carbon/ceramic, 25 mm", Sourcing.Buy, 15, 18.20m, new LotForLot { Minimum = 50 }, safety: 20, onHand: 90);
        Add("O-RING-KIT", "Nitrile O-ring kit", Sourcing.Buy, 5, 1.10m, new LotForLot { Multiple = 100 }, onHand: 400);
        Add("STUD-M12", "Stud M12 x 60, A4 stainless", Sourcing.Buy, 5, 0.62m, new LotForLot { Multiple = 500 }, safety: 200, onHand: 1500);
        Add("GASKET-VOL", "Volute gasket, aramid fibre", Sourcing.Buy, 8, 2.35m, new PeriodOrderQuantity(4), onHand: 80);
        Add("WEAR-RING", "Bronze wear ring", Sourcing.Buy, 12, 9.80m, new PeriodOrderQuantity(4), onHand: 40);
        Add("KEY-6MM", "Parallel key 6 x 6 x 25", Sourcing.Buy, 5, 0.18m, new LotForLot { Multiple = 250 }, onHand: 600);
        Add("STEEL-PLATE", "S275 steel plate, 8 mm, per kg", Sourcing.Buy, 7, 1.45m, new EconomicOrderQuantity(85, 0.25m), onHand: 900);
        Add("PAINT-EPOXY", "Two-pack epoxy, litre", Sourcing.Buy, 6, 14.50m, new PeriodOrderQuantity(6), onHand: 60);
        Add("FASTENER-PACK", "Fastener pack, pump to baseplate", Sourcing.Buy, 4, 3.20m, new LotForLot { Multiple = 50 }, onHand: 150);
        Add("SHAFT-BAR", "416 stainless bar, 30 mm, per metre", Sourcing.Buy, 12, 21.00m, new EconomicOrderQuantity(60, 0.22m), onHand: 45);
        Add("LAM-STACK", "Rotor lamination stack", Sourcing.Buy, 20, 16.75m, new PeriodOrderQuantity(3), onHand: 30);
        Add("FAN-COVER", "Motor fan and cowl", Sourcing.Buy, 9, 6.90m, new LotForLot { Minimum = 40 }, onHand: 50);
        Add("NAMEPLATE", "Engraved nameplate", Sourcing.Buy, 3, 0.95m, new LotForLot { Multiple = 100 }, onHand: 300);
        Add("PCB-CTRL", "Booster controller PCB", Sourcing.Buy, 30, 64.00m, new LotForLot { Minimum = 10 }, safety: 4, onHand: 12);
        Add("VFD-4KW", "Variable-frequency drive 4 kW", Sourcing.Buy, 25, 310.00m, new LotForLot(), safety: 2, onHand: 6);
        Add("ENCL-IP66", "IP66 enclosure, 400 x 300", Sourcing.Buy, 14, 48.00m, new FixedOrderQuantity(10), onHand: 8);

        // Common make items: seal kit (also sold as a spare) and control panel.
        Add("SEAL-KIT", "Seal kit: mechanical seal and O-rings", Sourcing.Make, 2, 22.40m, new PeriodOrderQuantity(2), safety: 15, onHand: 25);
        Uses("SEAL-KIT", "MECH-SEAL", 1);
        Uses("SEAL-KIT", "O-RING-KIT", 1, scrap: 0.02m);
        Route("SEAL-KIT", "ASSY", 0.5m, 0.10m);
        Add("CTRL-PANEL", "Booster control panel", Sourcing.Make, 6, 495.00m, new LotForLot(), onHand: 2);
        Uses("CTRL-PANEL", "PCB-CTRL", 1);
        Uses("CTRL-PANEL", "VFD-4KW", 1);
        Uses("CTRL-PANEL", "ENCL-IP66", 1);
        Route("CTRL-PANEL", "ASSY", 1.0m, 2.5m);
        Route("CTRL-PANEL", "TEST", 0.25m, 0.75m, 20);

        var pumps = new List<string>();
        for (var f = 0; f < families; f++)
        {
            var model = f < Models.Length ? Models[f] : $"CP-{300 + (f * 10)}";
            var large = f % 2 == 1;
            var bearing = large ? "BRG-6305" : "BRG-6204";
            var price = 380m + (f % 8 * 95m);
            pumps.Add(model);

            Add(model, $"{(model.StartsWith("SB", StringComparison.Ordinal) ? "Submersible" : "End-suction centrifugal")} pump {model}", Sourcing.Make, 3, price, new LotForLot(), safety: large ? 2 : 4, onHand: Math.Round((decimal)(rng.NextDouble() * 12), 0));
            Add($"{model}-MTR", $"Motor assembly for {model}", Sourcing.Make, 5, price * 0.38m, new PeriodOrderQuantity(2), onHand: Math.Round((decimal)(rng.NextDouble() * 8), 0));
            Add($"{model}-IMP", $"Impeller assembly for {model}", Sourcing.Make, 4, price * 0.12m, new PeriodOrderQuantity(2));
            Add($"{model}-VOL", $"Volute casing assembly for {model}", Sourcing.Make, 3, price * 0.16m, new PeriodOrderQuantity(2));
            Add($"{model}-BASE", $"Fabricated baseplate for {model}", Sourcing.Make, 2, price * 0.05m, new FixedOrderQuantity(10));
            Add($"{model}-ROTOR", $"Rotor and shaft for {model}", Sourcing.Make, 6, price * 0.09m, new PeriodOrderQuantity(3));
            Add($"{model}-STATOR", $"Wound stator for {model}", Sourcing.Buy, 15, price * 0.14m, new LotForLot { Minimum = 10 }, onHand: Math.Round((decimal)(rng.NextDouble() * 20), 0));
            Add($"{model}-IMP-CAST", $"Impeller casting for {model}", Sourcing.Buy, 25, price * 0.04m, new FixedOrderQuantity(25));
            Add($"{model}-VOL-CAST", $"Volute casting for {model}", Sourcing.Buy, 30, price * 0.07m, new FixedOrderQuantity(20));

            Uses(model, $"{model}-MTR", 1);
            Uses(model, $"{model}-IMP", 1);
            Uses(model, $"{model}-VOL", 1);
            Uses(model, $"{model}-BASE", 1);
            Uses(model, "SEAL-KIT", 1);
            Uses(model, "FASTENER-PACK", 1);
            Uses(model, "NAMEPLATE", 1);
            Uses($"{model}-MTR", $"{model}-STATOR", 1);
            Uses($"{model}-MTR", $"{model}-ROTOR", 1);
            Uses($"{model}-MTR", bearing, 2);
            Uses($"{model}-MTR", "FAN-COVER", 1);
            Uses($"{model}-ROTOR", "SHAFT-BAR", large ? 0.6m : 0.4m, scrap: 0.05m);
            Uses($"{model}-ROTOR", "LAM-STACK", 1);
            Uses($"{model}-ROTOR", "KEY-6MM", 1);
            Uses($"{model}-IMP", $"{model}-IMP-CAST", 1, scrap: 0.04m);
            Uses($"{model}-IMP", "WEAR-RING", 1);
            Uses($"{model}-IMP", "KEY-6MM", 1);
            Uses($"{model}-VOL", $"{model}-VOL-CAST", 1, scrap: 0.03m);
            Uses($"{model}-VOL", "GASKET-VOL", 1);
            Uses($"{model}-VOL", "STUD-M12", 8);
            Uses($"{model}-BASE", "STEEL-PLATE", large ? 38 : 24, scrap: 0.08m);
            Uses($"{model}-BASE", "PAINT-EPOXY", 0.4m);

            Route(model, "ASSY", 0.5m, 1.25m);
            Route(model, "TEST", 0.25m, 0.5m, 20);
            Route($"{model}-MTR", "WIND", 1.0m, 1.5m);
            Route($"{model}-ROTOR", "MACH", 1.5m, 0.8m);
            Route($"{model}-IMP", "MACH", 1.0m, 0.6m);
            Route($"{model}-VOL", "MACH", 1.5m, 0.9m);
            Route($"{model}-BASE", "FAB", 1.0m, 1.1m);
            Route($"{model}-BASE", "PAINT", 0.5m, 0.4m, 20);
        }

        // Engineering change: CP-080 impellers move to a revised casting from 1 February 2027.
        if (families >= 2)
        {
            Add("CP-080-IMP-CAST-B", "Impeller casting for CP-080, revision B", Sourcing.Buy, 25, 21.50m, new FixedOrderQuantity(25), onHand: 0);
            var cut = new DateOnly(2027, 2, 1);
            var old = bom.FindIndex(l => l.Parent == "CP-080-IMP" && l.Component == "CP-080-IMP-CAST");
            bom[old] = bom[old] with { EffectiveTo = cut };
            Uses("CP-080-IMP", "CP-080-IMP-CAST-B", 1, scrap: 0.04m, from: cut);
        }

        // Booster sets: two or three pumps plus a control panel, so a pump is both an end item and a component.
        for (var b = 0; b * 3 < families; b++)
        {
            var set = $"BS-{b + 1}X";
            Add(set, $"Booster set {b + 1}, {2 + (b % 2)} duty pumps", Sourcing.Make, 4, 2400m + (b * 600m), new LotForLot(), onHand: 1);
            Uses(set, pumps[b * 3], 2 + (b % 2));
            Uses(set, "CTRL-PANEL", 1);
            Uses(set, $"{pumps[b * 3]}-BASE", 1);
            Route(set, "ASSY", 2.0m, 6.0m);
            Route(set, "TEST", 0.5m, 2.0m, 20);
        }

        var settings = new PlanningSettings(PlanningStart, weeks);
        var demands = BuildDemand(rng, items.Values, settings);
        var receipts = BuildReceipts(rng, items.Values, settings);
        var centres = new List<WorkCentre>
        {
            new("ASSY", "Pump assembly cells", 40m, 0.85m),
            new("TEST", "Hydraulic test bay", 14m, 0.80m),
            new("WIND", "Motor winding", 44m, 0.80m),
            new("MACH", "CNC machining", 52m, 0.75m),
            new("FAB", "Fabrication and welding", 26m, 0.80m),
            new("PAINT", "Paint shop", 10m, 0.90m),
        };

        return new PlanningInputs([.. items.Values], bom, demands, receipts, centres, routings, settings);
    }

    private static List<Demand> BuildDemand(Random rng, IEnumerable<Item> items, PlanningSettings settings)
    {
        var demands = new List<Demand>();
        var so = 7100;
        foreach (var item in items.Where(i => i.Code.StartsWith("CP-", StringComparison.Ordinal) || i.Code.StartsWith("SB-", StringComparison.Ordinal) || i.Code.StartsWith("BS-", StringComparison.Ordinal)))
        {
            if (item.Code.Count(c => c == '-') > 1)
            {
                continue;
            }

            var booster = item.Code.StartsWith("BS-", StringComparison.Ordinal);
            var weekly = booster ? 1.5 : 6 + (rng.NextDouble() * 10);
            for (var w = 0; w < settings.Weeks; w++)
            {
                // Quieter over Christmas, busier into spring (building services season).
                var season = w is 2 or 3 ? 0.35 : 1 + (0.25 * Math.Sin((w - 6) / 26.0 * Math.PI));
                var due = settings.BucketStart(w).AddDays(4);
                demands.Add(new Demand($"FC-{item.Code}-W{w:D2}", item.Code, due, Math.Max(1, Math.Round((decimal)(weekly * season), 0)), DemandKind.Forecast));
                if (w < 8)
                {
                    var lines = rng.Next(0, booster ? 2 : 4);
                    for (var l = 0; l < lines; l++)
                    {
                        var qty = booster ? 1 : rng.Next(1, 9);
                        demands.Add(new Demand($"SO-{so++}", item.Code, settings.BucketStart(w).AddDays(rng.Next(0, 5)), qty, DemandKind.SalesOrder));
                    }
                }
            }
        }

        // Seal kits are also sold to customers as spares.
        for (var w = 0; w < settings.Weeks; w += 2)
        {
            demands.Add(new Demand($"FC-SEAL-KIT-W{w:D2}", "SEAL-KIT", settings.BucketStart(w).AddDays(2), 12, DemandKind.Forecast));
        }

        // One order well beyond the horizon, so the horizon warning shows up.
        demands.Add(new Demand($"SO-{so}", "CP-050", settings.BucketStart(settings.Weeks + 4), 20, DemandKind.SalesOrder));
        return demands;
    }

    private static List<ScheduledReceipt> BuildReceipts(Random rng, IEnumerable<Item> items, PlanningSettings settings)
    {
        var receipts = new List<ScheduledReceipt>();
        var po = 45000;
        var wo = 88000;
        foreach (var item in items.OrderBy(i => i.Code, StringComparer.Ordinal))
        {
            if (rng.NextDouble() > 0.45)
            {
                continue;
            }

            var isBuy = item.Sourcing == Sourcing.Buy;
            // A few receipts are already late (due last week), most are due in the next six weeks.
            var offset = rng.NextDouble() < 0.1 ? -5 : rng.Next(0, 42);
            var qty = item.Lot switch
            {
                FixedOrderQuantity f => f.Quantity,
                _ => Math.Max(item.Lot.Minimum, Math.Round((decimal)(10 + (rng.NextDouble() * 40)), 0)),
            };
            if (item.Lot.Multiple > 0)
            {
                qty = Math.Ceiling(qty / item.Lot.Multiple) * item.Lot.Multiple;
            }

            receipts.Add(new ScheduledReceipt(isBuy ? $"PO-{po++}" : $"WO-{wo++}", item.Code, settings.Start.AddDays(offset), qty));
        }

        return receipts;
    }
}
