namespace SmartCharging.Domain;

/// <summary>
/// A deterministic stand-in for a UK half-hourly import tariff and grid carbon intensity.
/// Shape: cheap overnight, a morning shoulder, a solar dip around midday, and a 16:00–19:00 peak,
/// with day-to-day noise from a seeded generator. Windy nights occasionally push prices below zero, as they do in Britain.
/// </summary>
public static class SyntheticMarket
{
    public static IReadOnlyList<decimal> Prices(DateTimeOffset start, int slots, int seed)
    {
        var rng = new Random(seed ^ start.DayOfYear);
        var windyNight = rng.NextDouble() < 0.25;
        var prices = new decimal[slots];
        for (var t = 0; t < slots; t++)
        {
            var at = UkLocal(start + (Slots.Length * t));
            var hour = at.Hour + (at.Minute / 60.0);
            double baseline = hour switch
            {
                >= 16 and < 19 => 34 + (6 * Math.Sin((hour - 16) / 3 * Math.PI)),
                >= 0 and < 5 => windyNight && hour is >= 2 and < 4 ? -2.5 : 9.5,
                >= 5 and < 7 => 14,
                >= 11 and < 15 => 16,
                >= 19 and < 23 => 21,
                >= 23 => 12,
                _ => 22,
            };
            var noise = (rng.NextDouble() - 0.5) * 3.0;
            prices[t] = Math.Round((decimal)(baseline + noise), 2);
        }

        return prices;
    }

    public static IReadOnlyList<double> Carbon(DateTimeOffset start, int slots, int seed)
    {
        var rng = new Random((seed * 31) ^ start.DayOfYear);
        var carbon = new double[slots];
        for (var t = 0; t < slots; t++)
        {
            var at = UkLocal(start + (Slots.Length * t));
            var hour = at.Hour + (at.Minute / 60.0);
            var shape = 140 + (70 * Math.Exp(-Math.Pow((hour - 17.5) / 2.0, 2))) - (45 * Math.Exp(-Math.Pow((hour - 13) / 2.5, 2)));
            carbon[t] = Math.Round(Math.Max(25, shape + ((rng.NextDouble() - 0.5) * 30)), 0);
        }

        return carbon;
    }

    /// <summary>Building base load (lighting, HVAC, depot workshop) in kW, highest in working hours.</summary>
    public static IReadOnlyList<double> BaseLoadKw(DateTimeOffset start, int slots, double peakKw, int seed)
    {
        var rng = new Random((seed * 17) ^ start.DayOfYear);
        var load = new double[slots];
        for (var t = 0; t < slots; t++)
        {
            var at = UkLocal(start + (Slots.Length * t));
            var working = at.Hour is >= 7 and < 18 && at.DayOfWeek is not (DayOfWeek.Saturday or DayOfWeek.Sunday);
            var level = working ? peakKw : peakKw * 0.3;
            load[t] = Math.Round(level * (0.9 + (rng.NextDouble() * 0.2)), 1);
        }

        return load;
    }

    private static readonly TimeZoneInfo London = FindLondon();

    public static DateTimeOffset UkLocal(DateTimeOffset at) => TimeZoneInfo.ConvertTime(at, London);

    private static TimeZoneInfo FindLondon()
    {
        try
        {
            return TimeZoneInfo.FindSystemTimeZoneById("Europe/London");
        }
        catch (TimeZoneNotFoundException)
        {
            return TimeZoneInfo.Utc;
        }
    }
}

/// <summary>A flexibility instruction from the distribution network operator: hold import below a cap for a window.</summary>
public sealed record FlexEvent(string Id, DateTimeOffset From, DateTimeOffset To, double ImportCapKw, decimal PoundsPerMwh);

/// <summary>Builds the per-slot headroom from the connection limit, base load and any flex events.</summary>
public static class Headroom
{
    public static (double[] HeadroomKw, bool[] FlexSlots) Build(
        SiteTopology site,
        DateTimeOffset horizonStart,
        IReadOnlyList<double> baseLoadKw,
        IEnumerable<FlexEvent> events)
    {
        var slots = baseLoadKw.Count;
        var headroom = new double[slots];
        var flex = new bool[slots];
        var eventList = events.ToList();
        for (var t = 0; t < slots; t++)
        {
            var slotStart = horizonStart + (Slots.Length * t);
            var cap = site.ImportCapacityKw;
            foreach (var e in eventList.Where(e => slotStart < e.To && slotStart + Slots.Length > e.From))
            {
                cap = Math.Min(cap, e.ImportCapKw);
                flex[t] = true;
            }

            headroom[t] = Math.Max(0, Math.Round(cap - baseLoadKw[t], 3));
        }

        return (headroom, flex);
    }
}
