using System.Collections.Concurrent;

namespace AdDecisioning.Domain;

/// <summary>
/// Opportunity cost of an impression for budget-capped lines.
/// <para>
/// Optimising each break on its own is myopic. A standard line buys a fixed number of impressions;
/// once it is going to sell out anyway, an impression spent on a cheap 10" spot now is one fewer
/// 30" spot later. So for each line the tracker counts how many requests it was eligible for, projects
/// that over the rest of the flight using the traffic curve, and compares it with the impressions it
/// has left. If eligible supply exceeds the remaining cap by a factor, each impression carries a shadow
/// price of roughly (1 - remaining / projected) times the line's best price. A line that will
/// under-deliver anyway has a shadow price of zero and is sold as eagerly as before.
/// </para>
/// </summary>
public sealed class ShadowPricer(TrafficCurve curve, double minElapsed = 0.02)
{
    private readonly ConcurrentDictionary<string, Counter> _eligible = new(StringComparer.Ordinal);

    public void RecordEligible(string lineItemId) => Interlocked.Increment(ref _eligible.GetOrAdd(lineItemId, _ => new Counter()).Value);

    public long Eligible(string lineItemId) => _eligible.TryGetValue(lineItemId, out var c) ? Interlocked.Read(ref c.Value) : 0;

    /// <summary>Share of remaining supply that is surplus to the line's remaining cap, 0..0.95.</summary>
    public double Scarcity(LineItem line, long committed, DateTimeOffset now)
    {
        ArgumentNullException.ThrowIfNull(line);
        if (line.Tier != Tier.Standard || line.ImpressionGoal <= 0)
        {
            return 0;
        }

        var flight = curve.Between(line.FlightStart, line.FlightEnd);
        var elapsed = flight <= 0 ? 1 : Math.Clamp(curve.Between(line.FlightStart, now) / flight, 0, 1);
        if (elapsed < minElapsed || elapsed >= 1)
        {
            return 0;
        }

        var remainingSupply = Eligible(line.Id) / elapsed * (1 - elapsed);
        var remainingCap = Math.Max(0, line.ImpressionGoal - committed);
        if (remainingSupply <= remainingCap || remainingSupply <= 0)
        {
            return 0;
        }

        return Math.Min(0.95, 1 - (remainingCap / remainingSupply));
    }

    /// <summary>Shadow price in millipence per impression: scarcity times the line's best spot price.</summary>
    public long ShadowPrice(LineItem line, long committed, DateTimeOffset now)
    {
        ArgumentNullException.ThrowIfNull(line);
        var scarcity = Scarcity(line, committed, now);
        if (scarcity <= 0)
        {
            return 0;
        }

        var best = line.Creatives.Max(c => LengthFactor.Price(line.CpmPence, c.DurationSeconds));
        return (long)(scarcity * best);
    }

    private sealed class Counter
    {
        public long Value;
    }
}
