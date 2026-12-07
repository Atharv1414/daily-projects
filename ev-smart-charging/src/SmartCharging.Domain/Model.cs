namespace SmartCharging.Domain;

/// <summary>Who the energy is for. Fleet vans must leave with their floor charge; visitors are best effort.</summary>
public enum Priority
{
    Visitor = 0,
    Staff = 1,
    Fleet = 2,
}

/// <summary>A distribution board inside the site. Each charger hangs off exactly one feeder.</summary>
public sealed record Feeder(string Id, double CapacityKw);

/// <summary>
/// The site's load-management tree: grid connection at the top, feeders below it, chargers below them.
/// <paramref name="ImportCapacityKw"/> is the agreed supply capacity (the DNO's limit), before base load.
/// </summary>
public sealed record SiteTopology(string Id, string Name, double ImportCapacityKw, IReadOnlyList<Feeder> Feeders)
{
    public Feeder Feeder(string id) =>
        Feeders.FirstOrDefault(f => f.Id == id) ?? throw new ArgumentException($"Unknown feeder '{id}'.", nameof(id));
}

/// <summary>
/// One plugged-in vehicle as the planner sees it, in slot units.
/// <paramref name="FirstSlot"/> is the first half-hour it can charge in; <paramref name="EndSlot"/> is exclusive.
/// Energies are in watt-hours so the optimiser can work in integers.
/// </summary>
public sealed record SessionDemand(
    string Id,
    string FeederId,
    int FirstSlot,
    int EndSlot,
    long RequiredWh,
    long FloorWh,
    double MaxKw,
    Priority Priority)
{
    public int WindowSlots => Math.Max(0, EndSlot - FirstSlot);

    /// <summary>Most energy the vehicle can physically take in one half-hour slot.</summary>
    public long MaxWhPerSlot => (long)Math.Floor(MaxKw * Slots.SlotHours * 1000.0);

    /// <summary>Spare time (in slots) if it charged flat out from now on. Negative means it can never finish.</summary>
    public double LaxitySlots => MaxWhPerSlot == 0 ? double.NegativeInfinity : WindowSlots - (double)RequiredWh / MaxWhPerSlot;

    public bool ActiveIn(int slot) => slot >= FirstSlot && slot < EndSlot;
}

/// <summary>
/// Everything a strategy needs for one planning run: prices, carbon and headroom per half-hour slot plus the sessions.
/// <paramref name="SiteHeadroomKw"/> is already reduced by the building's own base load and by any flexibility turn-down.
/// </summary>
public sealed record PlanningProblem(
    SiteTopology Site,
    DateTimeOffset HorizonStart,
    IReadOnlyList<decimal> PricePencePerKwh,
    IReadOnlyList<double> CarbonGramsPerKwh,
    IReadOnlyList<double> SiteHeadroomKw,
    IReadOnlyList<SessionDemand> Sessions,
    decimal CarbonPencePerKg = 0m)
{
    public int SlotCount => PricePencePerKwh.Count;

    public void Validate()
    {
        if (SlotCount == 0)
        {
            throw new DomainException("The planning horizon has no slots.");
        }

        if (CarbonGramsPerKwh.Count != SlotCount || SiteHeadroomKw.Count != SlotCount)
        {
            throw new DomainException("Price, carbon and headroom series must all cover the same slots.");
        }

        if (SiteHeadroomKw.Any(h => h < 0 || double.IsNaN(h)))
        {
            throw new DomainException("Site headroom cannot be negative.");
        }

        var seen = new HashSet<string>(StringComparer.Ordinal);
        foreach (var s in Sessions)
        {
            if (!seen.Add(s.Id))
            {
                throw new DomainException($"Session '{s.Id}' appears twice.");
            }

            _ = Site.Feeder(s.FeederId);
            if (s.RequiredWh < 0 || s.FloorWh < 0 || s.FloorWh > s.RequiredWh)
            {
                throw new DomainException($"Session '{s.Id}' has inconsistent energy (floor must be between 0 and required).");
            }

            if (s.MaxKw <= 0)
            {
                throw new DomainException($"Session '{s.Id}' must accept some power.");
            }
        }
    }

    /// <summary>Price used by cost-aware strategies: tariff plus the shadow price of carbon.</summary>
    public decimal EffectivePence(int slot) =>
        PricePencePerKwh[slot] + (CarbonPencePerKg * (decimal)CarbonGramsPerKwh[slot] / 1000m);
}

/// <summary>Watt-hours given to each session in each slot. Rows are sessions (in problem order), columns are slots.</summary>
public sealed class Schedule
{
    private readonly long[,] _wh;

    public Schedule(string strategy, PlanningProblem problem)
    {
        Strategy = strategy;
        Problem = problem;
        _wh = new long[problem.Sessions.Count, problem.SlotCount];
    }

    public string Strategy { get; }

    public PlanningProblem Problem { get; }

    public long this[int session, int slot]
    {
        get => _wh[session, slot];
        set => _wh[session, slot] = value;
    }

    public long DeliveredWh(int session)
    {
        long total = 0;
        for (var t = 0; t < Problem.SlotCount; t++)
        {
            total += _wh[session, t];
        }

        return total;
    }

    public double SiteKw(int slot)
    {
        long total = 0;
        for (var i = 0; i < Problem.Sessions.Count; i++)
        {
            total += _wh[i, slot];
        }

        return Slots.WhToKw(total);
    }

    public double FeederKw(string feederId, int slot)
    {
        long total = 0;
        for (var i = 0; i < Problem.Sessions.Count; i++)
        {
            if (Problem.Sessions[i].FeederId == feederId)
            {
                total += _wh[i, slot];
            }
        }

        return Slots.WhToKw(total);
    }

    /// <summary>The power limit to send to a charger for a slot (what OCPP calls a charging profile).</summary>
    public double SetpointKw(int session, int slot) => Slots.WhToKw(_wh[session, slot]);
}

public static class Slots
{
    public const double SlotHours = 0.5;
    public static readonly TimeSpan Length = TimeSpan.FromMinutes(30);

    public static double WhToKw(long wh) => wh / 1000.0 / SlotHours;

    public static long KwToWh(double kw) => (long)Math.Floor(kw * SlotHours * 1000.0 + 1e-9);

    /// <summary>Rounds down to the start of the UK settlement period (:00 or :30) containing the instant.</summary>
    public static DateTimeOffset Floor(DateTimeOffset at)
    {
        var utc = at.ToUniversalTime();
        var minutes = utc.Minute < 30 ? 0 : 30;
        return new DateTimeOffset(utc.Year, utc.Month, utc.Day, utc.Hour, minutes, 0, TimeSpan.Zero);
    }

    /// <summary>The first whole slot starting at or after the instant.</summary>
    public static int FirstWholeSlot(DateTimeOffset horizonStart, DateTimeOffset at)
    {
        var offset = (at - horizonStart).TotalMinutes / 30.0;
        return (int)Math.Ceiling(offset - 1e-9);
    }

    /// <summary>The slot index at which charging must stop for a vehicle leaving at the instant (exclusive).</summary>
    public static int EndSlot(DateTimeOffset horizonStart, DateTimeOffset at)
    {
        var offset = (at - horizonStart).TotalMinutes / 30.0;
        return (int)Math.Floor(offset + 1e-9);
    }
}

public sealed class DomainException(string message) : Exception(message);
