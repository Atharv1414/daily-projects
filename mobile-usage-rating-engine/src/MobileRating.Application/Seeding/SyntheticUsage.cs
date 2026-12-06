using System.Globalization;
using MobileRating.Domain;

namespace MobileRating.Application.Seeding;

/// <summary>A generated customer base and a month of mediation output, in arrival order.</summary>
public sealed record SyntheticData(IReadOnlyList<Subscriber> Subscribers, IReadOnlyList<UsageEvent> Events);

/// <summary>
/// Seeded generator for realistic, messy CDR feeds: heavy-user skew, duplicate deliveries, records delivered out of
/// order, malformed rows, roaming, service and premium numbers, and customers with spend caps.
/// </summary>
public static class SyntheticUsage
{
    public static SyntheticData Generate(int subscriberCount, int eventCount, BillingCycle cycle, int seed = 42)
    {
        var rng = new Random(seed);
        var plans = PlanCatalogue.All;
        var subscribers = new List<Subscriber>(subscriberCount);
        for (var i = 0; i < subscriberCount; i++)
        {
            var plan = plans[Weighted(rng, [0.15, 0.40, 0.30, 0.15])];
            var joined = rng.NextDouble() < 0.06 ? cycle.FirstDay.AddDays(rng.Next(1, cycle.Days)) : cycle.FirstDay.AddMonths(-rng.Next(1, 36));
            decimal? cap = rng.NextDouble() < 0.25 ? new[] { 0m, 5m, 10m, 20m }[rng.Next(4)] : null;
            subscribers.Add(new Subscriber($"4477{i:D8}", plan.Code, joined, cap, rng.NextDouble() < 0.05));
        }

        // Zipf-like activity: a minority of subscribers produce most of the records.
        var weights = subscribers.Select((_, i) => 1.0 / Math.Pow(i + 1, 0.6)).ToArray();
        var order = Enumerable.Range(0, subscriberCount).OrderBy(_ => rng.Next()).ToArray();
        var cumulative = new double[subscriberCount];
        double sum = 0;
        for (var i = 0; i < subscriberCount; i++)
        {
            sum += weights[i];
            cumulative[i] = sum;
        }

        var start = new DateTimeOffset(cycle.FirstDay.ToDateTime(TimeOnly.MinValue), TimeSpan.Zero);
        var spanSeconds = cycle.Days * 86_400 - 1;
        var events = new List<UsageEvent>(eventCount + eventCount / 20);
        for (var i = 0; i < eventCount; i++)
        {
            var pick = Array.BinarySearch(cumulative, rng.NextDouble() * sum);
            var subscriber = subscribers[order[pick < 0 ? ~pick : pick]];
            var startedAt = start.AddSeconds(spanSeconds * (double)i / eventCount + rng.Next(0, 60));
            events.Add(MakeEvent(rng, subscriber, startedAt, i));
        }

        // Out-of-order delivery: ~4% of records are swapped with one up to 200 places later.
        for (var i = 0; i < events.Count; i++)
        {
            if (rng.NextDouble() < 0.04)
            {
                var j = Math.Min(events.Count - 1, i + rng.Next(1, 200));
                (events[i], events[j]) = (events[j], events[i]);
            }
        }

        // Duplicate deliveries (~2%) arrive shortly after the original.
        var withDupes = new List<UsageEvent>(events.Count + events.Count / 40);
        foreach (var e in events)
        {
            withDupes.Add(e);
            if (rng.NextDouble() < 0.02)
            {
                withDupes.Add(e);
            }
        }

        return new SyntheticData(subscribers, withDupes);
    }

    private static UsageEvent MakeEvent(Random rng, Subscriber s, DateTimeOffset at, int i)
    {
        var source = i % 3 == 0 ? "msc-lon-01" : i % 3 == 1 ? "msc-man-02" : "pgw-01";
        var id = $"{source}-{i:D8}";
        var country = rng.NextDouble() switch
        {
            < 0.08 => new[] { "FR", "ES", "IE", "IT", "DE", "PT", "GR", "NL" }[rng.Next(8)],
            < 0.09 => new[] { "US", "AE", "TH", "AU", "IN" }[rng.Next(5)],
            _ => "GB",
        };

        // ~0.5% malformed: bad MSISDN or negative quantity, as real mediation feeds occasionally produce.
        var msisdn = rng.NextDouble() < 0.002 ? "07" + s.Msisdn[4..] : s.Msisdn;
        var type = (UsageType)Weighted(rng, [0.30, 0.20, 0.50]);
        return type switch
        {
            UsageType.Data => new UsageEvent("pgw-01", id, msisdn, type, at, (long)Math.Exp(Normal(rng, 15.2, 1.6)), null, country),
            UsageType.Sms => new UsageEvent(source, id, msisdn, type, at, rng.NextDouble() < 0.9 ? 1 : 2, Destination(rng), country),
            _ => new UsageEvent(source, id, msisdn, type, at, rng.NextDouble() < 0.003 ? -5 : (long)(-Math.Log(1 - rng.NextDouble()) * 180), Destination(rng), country),
        };
    }

    private static string Destination(Random rng) => rng.NextDouble() switch
    {
        < 0.60 => "07" + rng.Next(100_000_000, 999_999_999).ToString(CultureInfo.InvariantCulture),
        < 0.80 => "020" + rng.Next(10_000_000, 99_999_999).ToString(CultureInfo.InvariantCulture),
        < 0.84 => "0800" + rng.Next(1_000_000, 9_999_999).ToString(CultureInfo.InvariantCulture),
        < 0.87 => (rng.Next(2) == 0 ? "0844" : "0871") + rng.Next(1_000_000, 9_999_999).ToString(CultureInfo.InvariantCulture),
        < 0.88 => "0906" + rng.Next(1_000_000, 9_999_999).ToString(CultureInfo.InvariantCulture),
        < 0.89 => "070" + rng.Next(10_000_000, 99_999_999).ToString(CultureInfo.InvariantCulture),
        < 0.93 => "+33" + rng.Next(100_000_000, 999_999_999).ToString(CultureInfo.InvariantCulture),
        < 0.96 => "+91" + rng.Next(100_000_000, 999_999_999).ToString(CultureInfo.InvariantCulture),
        < 0.962 => "999",
        < 0.965 => "116123",
        _ => "03" + rng.Next(100_000_000, 999_999_999).ToString(CultureInfo.InvariantCulture),
    };

    private static int Weighted(Random rng, double[] weights)
    {
        var x = rng.NextDouble() * weights.Sum();
        for (var i = 0; i < weights.Length; i++)
        {
            x -= weights[i];
            if (x < 0)
            {
                return i;
            }
        }

        return weights.Length - 1;
    }

    private static double Normal(Random rng, double mean, double sd) =>
        mean + sd * Math.Sqrt(-2 * Math.Log(1 - rng.NextDouble())) * Math.Cos(2 * Math.PI * rng.NextDouble());

    public static async Task WriteCsvAsync(IEnumerable<UsageEvent> events, TextWriter writer, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(events);
        ArgumentNullException.ThrowIfNull(writer);
        await writer.WriteLineAsync(Pipeline.CsvUsageReader.Header.AsMemory(), ct);
        foreach (var e in events)
        {
            var line = string.Join(',', e.Source, e.EventId, e.Msisdn, e.Type.ToString().ToUpperInvariant(),
                e.StartedAt.ToString("O", CultureInfo.InvariantCulture), e.Quantity.ToString(CultureInfo.InvariantCulture), e.CalledNumber ?? string.Empty, e.Country);
            await writer.WriteLineAsync(line.AsMemory(), ct);
        }
    }
}
