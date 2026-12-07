namespace SmartCharging.Domain;

/// <summary>A synthetic plug-in, in wall-clock time, before it is turned into slot units.</summary>
public sealed record PlugIn(
    string Id,
    string ChargerId,
    string FeederId,
    string VehicleRef,
    DateTimeOffset PluggedInAt,
    DateTimeOffset DepartsAt,
    double RequestedKwh,
    double FloorKwh,
    double MaxKw,
    Priority Priority);

public sealed record Charger(string Id, string FeederId, double RatedKw, bool DirectCurrent);

/// <summary>
/// Calderbrook Depot: a (fictional) council depot that charges its own electric vans overnight,
/// lets staff charge by day and runs a small public rapid hub at the gate, all behind one 250 kVA supply.
/// </summary>
public static class Calderbrook
{
    public static readonly SiteTopology Site = new(
        "calderbrook",
        "Calderbrook Depot",
        ImportCapacityKw: 250,
        [new Feeder("fleet-board", 120), new Feeder("staff-board", 50), new Feeder("public-hub", 150)]);

    public static readonly IReadOnlyList<Charger> Chargers = BuildChargers();

    public const double BaseLoadPeakKw = 70;

    private static List<Charger> BuildChargers()
    {
        var list = new List<Charger>();
        for (var i = 1; i <= 14; i++)
        {
            list.Add(new Charger($"F{i:D2}", "fleet-board", 22, false));
        }

        for (var i = 1; i <= 12; i++)
        {
            list.Add(new Charger($"S{i:D2}", "staff-board", 7.4, false));
        }

        for (var i = 1; i <= 4; i++)
        {
            list.Add(new Charger($"R{i}", "public-hub", 50, true));
        }

        return list;
    }

    /// <summary>
    /// One operating day from 12:00 to 18:00 the next day (60 slots): vans return in the evening and leave early,
    /// staff charge in the morning, visitors use the rapid hub in short bursts. Deterministic for a seed.
    /// About one session in eight asks for more than its charger can deliver in the time, as real drivers do.
    /// </summary>
    public static List<PlugIn> Day(DateTimeOffset noon, int seed, double busyness = 1.0)
    {
        var rng = new Random(seed);
        var sessions = new List<PlugIn>();
        var vans = (int)Math.Round(14 * Math.Min(1.0, busyness));
        for (var v = 0; v < vans; v++)
        {
            var back = noon.AddHours(4 + (rng.NextDouble() * 3.5));
            var leaves = noon.AddHours(18.5 + (rng.NextDouble() * 1.5));
            var kwh = Math.Round(28 + (rng.NextDouble() * 40), 1);
            sessions.Add(new($"van-{seed}-{v:D2}", $"F{v + 1:D2}", "fleet-board", $"CB{70 + v} VAN", back, leaves, kwh, kwh, 22 * (rng.NextDouble() < 0.3 ? 0.5 : 1.0), Priority.Fleet));
        }

        var staff = (int)Math.Round(12 * Math.Min(1.0, busyness));
        for (var s = 0; s < staff; s++)
        {
            var arrive = noon.AddHours(19.5 + (rng.NextDouble() * 2));
            var leave = arrive.AddHours(7.5 + (rng.NextDouble() * 1.5));
            var kwh = Math.Round(8 + (rng.NextDouble() * 32), 1);
            sessions.Add(new($"staff-{seed}-{s:D2}", $"S{s + 1:D2}", "staff-board", $"STAFF{s:D2}", arrive, leave, kwh, Math.Round(kwh * 0.4, 1), 7.4, Priority.Staff));
        }

        var visitors = (int)Math.Round(26 * busyness);
        var bayFree = new DateTimeOffset[4];
        Array.Fill(bayFree, noon);
        for (var k = 0; k < visitors; k++)
        {
            var arrive = noon.AddHours(rng.NextDouble() < 0.55 ? rng.NextDouble() * 10 : 19 + (rng.NextDouble() * 10.5));
            var bay = Array.IndexOf(bayFree, bayFree.Min());
            if (bayFree[bay] > arrive)
            {
                arrive = bayFree[bay];
            }

            var stay = TimeSpan.FromMinutes(30 + (rng.Next(0, 4) * 30));
            var leave = arrive + stay;
            if (leave > noon.AddHours(30))
            {
                continue;
            }

            bayFree[bay] = leave;
            var kwh = Math.Round(15 + (rng.NextDouble() * 35), 1);
            sessions.Add(new($"visit-{seed}-{k:D2}", $"R{bay + 1}", "public-hub", $"V{k:D3}", arrive, leave, kwh, Math.Round(kwh * 0.6, 1), 50, Priority.Visitor));
        }

        return sessions;
    }

    /// <summary>Converts wall-clock plug-ins into the slot-unit demand the strategies plan with.</summary>
    public static PlanningProblem Problem(DateTimeOffset horizonStart, int slots, IEnumerable<PlugIn> plugIns, int seed, IEnumerable<FlexEvent>? flex = null, decimal carbonPencePerKg = 0m)
    {
        var baseLoad = SyntheticMarket.BaseLoadKw(horizonStart, slots, BaseLoadPeakKw, seed);
        var (headroom, _) = Headroom.Build(Site, horizonStart, baseLoad, flex ?? []);
        var demand = plugIns.Select(p => ToDemand(p, horizonStart, delivered: 0)).ToList();
        return new PlanningProblem(
            Site,
            horizonStart,
            SyntheticMarket.Prices(horizonStart, slots, seed),
            SyntheticMarket.Carbon(horizonStart, slots, seed),
            headroom,
            demand,
            carbonPencePerKg);
    }

    public static SessionDemand ToDemand(PlugIn p, DateTimeOffset horizonStart, long delivered)
    {
        var required = Math.Max(0, (long)Math.Round(p.RequestedKwh * 1000) - delivered);
        var floor = Math.Min(required, Math.Max(0, (long)Math.Round(p.FloorKwh * 1000) - delivered));
        return new SessionDemand(
            p.Id,
            p.FeederId,
            Math.Max(0, Slots.FirstWholeSlot(horizonStart, p.PluggedInAt)),
            Slots.EndSlot(horizonStart, p.DepartsAt),
            required,
            floor,
            p.MaxKw,
            p.Priority);
    }
}
