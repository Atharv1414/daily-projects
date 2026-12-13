using AdDecisioning.Application.Persistence;
using AdDecisioning.Domain;

namespace AdDecisioning.Application.Services;

public sealed record DeliveryLine(
    string LineItemId,
    string Advertiser,
    Tier Tier,
    long Goal,
    long Delivered,
    long Reserved,
    decimal RevenuePounds,
    double ExpectedByNow,
    double PacingRatio,
    double Scarcity,
    long LateBeacons,
    string Status);

public sealed record DeliveryReport(DateTimeOffset At, decimal RevenuePounds, long Impressions, int OpenReservations, int QueuedWrites, IReadOnlyList<DeliveryLine> Lines);

/// <summary>Delivery and pacing per line, from stored impressions plus the live ledger.</summary>
public sealed class ReportService(AdStore store, EngineState state, WriteChannel queue, TimeProvider clock)
{
    public async Task<DeliveryReport> DeliveryAsync(CancellationToken ct = default)
    {
        var now = clock.GetUtcNow();
        var rows = (await store.DeliveryAsync(ct)).ToDictionary(r => r.LineItemId, StringComparer.Ordinal);
        var lines = new List<DeliveryLine>();
        foreach (var line in state.Book)
        {
            var row = rows.GetValueOrDefault(line.Id) ?? new DeliveryRow(line.Id, 0, 0, 0);
            var (_, reserved) = state.Ledger.Snapshot(line.Id);
            var flight = state.Pacing.Curve.Between(line.FlightStart, line.FlightEnd);
            var fraction = flight <= 0 ? 1 : Math.Clamp(state.Pacing.Curve.Between(line.FlightStart, now) / flight, 0, 1);
            var expected = line.ImpressionGoal * fraction;
            var ratio = expected <= 0 ? 0 : row.Impressions / expected;
            lines.Add(new DeliveryLine(
                line.Id,
                line.Advertiser,
                line.Tier,
                line.ImpressionGoal,
                row.Impressions,
                reserved,
                row.RevenueMillipence / 100_000m,
                Math.Round(expected, 1),
                Math.Round(ratio, 3),
                Math.Round(state.Engine.Shadow.Scarcity(line, row.Impressions + reserved, now), 3),
                row.LateBeacons,
                Status(line, row.Impressions, ratio, now)));
        }

        return new DeliveryReport(now, lines.Sum(l => l.RevenuePounds), lines.Sum(l => l.Delivered), state.Ledger.OpenReservations, queue.Count, lines);
    }

    private static string Status(LineItem line, long delivered, double ratio, DateTimeOffset now)
    {
        if (line.Tier == Tier.House)
        {
            return "house";
        }

        if (now < line.FlightStart)
        {
            return "not started";
        }

        if (line.ImpressionGoal > 0 && delivered >= line.ImpressionGoal)
        {
            return delivered > line.ImpressionGoal ? "over-delivered" : "complete";
        }

        if (now >= line.FlightEnd)
        {
            return "under-delivered";
        }

        return ratio switch
        {
            < 0.9 => "behind",
            > 1.1 => "ahead",
            _ => "on pace",
        };
    }
}
