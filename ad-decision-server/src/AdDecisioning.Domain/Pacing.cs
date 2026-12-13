namespace AdDecisioning.Domain;

/// <summary>
/// Expected share of a day's ad requests in each UK hour. Delivery is paced against this curve rather
/// than against the clock, so a campaign is not "behind" at 04:00 just because nobody is watching.
/// </summary>
public sealed class TrafficCurve
{
    /// <summary>Streaming viewing shape for a UK service: quiet overnight, a lunchtime bump, a 20:00-22:00 peak.</summary>
    public static readonly TrafficCurve UkStreaming = new(
    [
        1.6, 0.9, 0.5, 0.3, 0.3, 0.4, 0.8, 1.6, 2.2, 2.4, 2.6, 2.9,
        3.4, 3.3, 3.1, 3.3, 3.9, 4.8, 6.2, 7.6, 9.4, 9.8, 8.1, 4.6,
    ]);

    private readonly double[] _share;
    private readonly double[] _cumulative;

    public TrafficCurve(IReadOnlyList<double> hourlyWeights)
    {
        ArgumentNullException.ThrowIfNull(hourlyWeights);
        if (hourlyWeights.Count != 24 || hourlyWeights.Any(w => w < 0 || double.IsNaN(w)) || hourlyWeights.Sum() <= 0)
        {
            throw new ArgumentException("A traffic curve needs 24 non-negative hourly weights.", nameof(hourlyWeights));
        }

        var total = hourlyWeights.Sum();
        _share = hourlyWeights.Select(w => w / total).ToArray();
        _cumulative = new double[25];
        for (var h = 0; h < 24; h++)
        {
            _cumulative[h + 1] = _cumulative[h] + _share[h];
        }
    }

    public double Share(int hour) => _share[hour];

    /// <summary>Traffic between two instants, in "days of traffic" (1.0 = one full UK day), linear within an hour.</summary>
    public double Between(DateTimeOffset from, DateTimeOffset to)
    {
        if (to <= from)
        {
            return 0;
        }

        return Position(to) - Position(from);
    }

    /// <summary>Traffic elapsed since a fixed epoch, so differences give traffic over any interval.</summary>
    private double Position(DateTimeOffset instant)
    {
        var local = UkClock.ToUk(instant);
        var days = (local.Date - DateTime.UnixEpoch.Date).TotalDays;
        var hourFraction = (local.Minute * 60.0 + local.Second) / 3600.0;
        return days + _cumulative[local.Hour] + (_share[local.Hour] * hourFraction);
    }
}

/// <summary>What pacing decided for one line item on one request.</summary>
public readonly record struct PacingVerdict(bool Throttled, double Ratio, double Boost);

/// <summary>
/// Even delivery against the traffic curve. The ratio is delivered (including in-flight reservations)
/// over what should have been delivered by now. Ahead of plan, a line is throttled with a probability
/// that rises with the lead; behind plan, its value in the optimiser is boosted so it wins more breaks.
/// Throttling uses a stable hash of the request and line, so replays make the same decision.
/// </summary>
public sealed class PacingController(TrafficCurve curve, double tolerance = 0.05, double maxBoost = 3.0)
{
    public TrafficCurve Curve { get; } = curve;

    public PacingVerdict Evaluate(LineItem line, long deliveredOrReserved, DateTimeOffset now, string requestId)
    {
        ArgumentNullException.ThrowIfNull(line);
        if (line.ImpressionGoal <= 0 || line.Tier == Tier.House)
        {
            return new PacingVerdict(false, 1.0, 1.0);
        }

        var flight = Curve.Between(line.FlightStart, line.FlightEnd);
        var elapsed = Curve.Between(line.FlightStart, now);
        var expectedFraction = flight <= 0 ? 1.0 : Math.Clamp(elapsed / flight, 0, 1);

        // Allow a small floor so the first requests of a flight are not all throttled.
        var expected = Math.Max(line.ImpressionGoal * expectedFraction, Math.Min(line.ImpressionGoal, 50));
        var ratio = deliveredOrReserved / expected;
        if (ratio > 1 + tolerance)
        {
            // At 1+tolerance nothing is dropped; at double the plan almost everything is.
            var dropProbability = Math.Clamp((ratio - 1 - tolerance) / (1 - tolerance), 0, 0.98);
            var roll = StableHash.Unit(requestId, line.Id);
            return new PacingVerdict(roll < dropProbability, ratio, 1.0);
        }

        var boost = ratio >= 1 ? 1.0 : Math.Min(maxBoost, 1.0 / Math.Max(ratio, 1.0 / maxBoost));
        return new PacingVerdict(false, ratio, boost);
    }
}

/// <summary>FNV-1a over UTF-16 code units: stable across processes, unlike string.GetHashCode.</summary>
public static class StableHash
{
    public static ulong Of(string a, string b)
    {
        ArgumentNullException.ThrowIfNull(a);
        ArgumentNullException.ThrowIfNull(b);
        var hash = 14695981039346656037UL;
        foreach (var c in a)
        {
            hash = (hash ^ c) * 1099511628211UL;
        }

        hash = (hash ^ '|') * 1099511628211UL;
        foreach (var c in b)
        {
            hash = (hash ^ c) * 1099511628211UL;
        }

        // Final avalanche (splitmix64) so similar keys spread evenly.
        hash ^= hash >> 30;
        hash *= 0xbf58476d1ce4e5b9UL;
        hash ^= hash >> 27;
        hash *= 0x94d049bb133111ebUL;
        hash ^= hash >> 31;
        return hash;
    }

    /// <summary>A value in [0, 1).</summary>
    public static double Unit(string a, string b) => (Of(a, b) >> 11) * (1.0 / (1UL << 53));
}
