using System.Diagnostics;

namespace AdDecisioning.Domain;

public sealed record SimulationResult(
    string Assembler,
    int Requests,
    long RevenueMillipence,
    long SecondsOffered,
    long SecondsFilled,
    long PaidSecondsFilled,
    int Impressions,
    int DroppedBreaks,
    IReadOnlyDictionary<string, (long Delivered, long Goal)> Delivery,
    IReadOnlyList<string> AuditProblems,
    int FrequencyViolations,
    long OverCap,
    double P50Microseconds,
    double P99Microseconds)
{
    public double FillRate => SecondsOffered == 0 ? 0 : (double)SecondsFilled / SecondsOffered;

    public double PaidFillRate => SecondsOffered == 0 ? 0 : (double)PaidSecondsFilled / SecondsOffered;

    public decimal RevenuePounds => RevenueMillipence / 100_000m;

    /// <summary>Delivered over goal for sponsorship and guaranteed lines, capped at 100% per line.</summary>
    public double GuaranteedDelivery(IReadOnlyList<LineItem> book)
    {
        ArgumentNullException.ThrowIfNull(book);
        var contracted = book.Where(l => l.Tier is Tier.Sponsorship or Tier.Guaranteed).ToList();
        var goal = contracted.Sum(l => l.ImpressionGoal);
        var delivered = contracted.Sum(l => Math.Min(Delivery[l.Id].Delivered, l.ImpressionGoal));
        return goal == 0 ? 1 : (double)delivered / goal;
    }
}

/// <summary>
/// Replays a request stream through a fresh engine. Each break's beacons arrive a few seconds later,
/// except for a share of breaks the viewer abandons; those reservations expire and are released.
/// Every decision is audited by <see cref="PolicyAuditor"/> and frequency caps are re-counted
/// independently of the engine's own store.
/// </summary>
public static class Simulator
{
    public static SimulationResult Run(IReadOnlyList<LineItem> book, IReadOnlyList<AdRequest> requests, IPodAssembler assembler, bool shadowPrices = true, double abandonRate = 0.08, int seed = 11)
    {
        ArgumentNullException.ThrowIfNull(book);
        ArgumentNullException.ThrowIfNull(requests);
        ArgumentNullException.ThrowIfNull(assembler);
        var ledger = new BudgetLedger();
        foreach (var line in book)
        {
            ledger.SetCap(line.Id, line.Tier == Tier.House ? 0 : line.ImpressionGoal);
        }

        var settings = new EngineSettings(IncludeTrace: false, UseShadowPrices: shadowPrices);
        var engine = new DecisionEngine(ledger, new FrequencyStore(TimeSpan.FromHours(24)), new PacingController(TrafficCurve.UkStreaming), assembler, settings);
        var byId = book.ToDictionary(l => l.Id, StringComparer.Ordinal);
        var rng = new Random(seed);
        var seen = new Dictionary<(string, string), List<DateTimeOffset>>();
        var problems = new List<string>();
        var latencies = new double[requests.Count];
        long revenue = 0, offered = 0, filled = 0, paid = 0;
        int impressions = 0, dropped = 0, freqViolations = 0;
        var pending = new Queue<(DateTimeOffset Due, Decision Decision)>();
        var sw = new Stopwatch();

        for (var i = 0; i < requests.Count; i++)
        {
            var request = requests[i];
            while (pending.Count > 0 && pending.Peek().Due <= request.At)
            {
                var (_, d) = pending.Dequeue();
                foreach (var ad in d.Ads)
                {
                    ledger.Confirm(DecisionEngine.ReservationKey(d.DecisionId, ad.Slot), ad.LineItemId);
                    revenue += ad.PriceMillipence;
                    impressions++;
                }
            }

            ledger.ReleaseExpired(request.At);

            sw.Restart();
            var decision = engine.Decide(request, book, $"d{i}");
            sw.Stop();
            latencies[i] = sw.Elapsed.TotalMicroseconds;

            offered += decision.PodSecondsOffered;
            filled += decision.PodSecondsFilled;
            paid += decision.Ads.Where(a => a.Tier != Tier.House).Sum(a => a.DurationSeconds);
            problems.AddRange(PolicyAuditor.Audit(request, decision, byId));
            freqViolations += CountFrequency(request, decision, byId, seen);

            if (rng.NextDouble() < abandonRate)
            {
                dropped++;
            }
            else
            {
                pending.Enqueue((request.At.AddSeconds(5 + rng.Next(40)), decision));
            }
        }

        foreach (var (_, d) in pending)
        {
            foreach (var ad in d.Ads)
            {
                ledger.Confirm(DecisionEngine.ReservationKey(d.DecisionId, ad.Slot), ad.LineItemId);
                revenue += ad.PriceMillipence;
                impressions++;
            }
        }

        var delivery = book.ToDictionary(l => l.Id, l => (ledger.Snapshot(l.Id).Delivered, l.ImpressionGoal), StringComparer.Ordinal);
        var overCap = book.Where(l => l.ImpressionGoal > 0).Sum(l => Math.Max(0, delivery[l.Id].Delivered - l.ImpressionGoal));
        Array.Sort(latencies);
        return new SimulationResult(
            shadowPrices ? assembler.Name + "+shadow" : assembler.Name,
            requests.Count,
            revenue,
            offered,
            filled,
            paid,
            impressions,
            dropped,
            delivery,
            problems,
            freqViolations,
            overCap,
            Percentile(latencies, 0.50),
            Percentile(latencies, 0.99));
    }

    private static int CountFrequency(AdRequest request, Decision decision, Dictionary<string, LineItem> byId, Dictionary<(string, string), List<DateTimeOffset>> seen)
    {
        var violations = 0;
        foreach (var ad in decision.Ads)
        {
            var key = (request.HouseholdId, ad.LineItemId);
            if (!seen.TryGetValue(key, out var times))
            {
                times = [];
                seen[key] = times;
            }

            if (byId[ad.LineItemId].Cap is { } cap)
            {
                var since = request.At.AddMinutes(-cap.WindowMinutes);
                if (times.Count(t => t > since) >= cap.MaxImpressions)
                {
                    violations++;
                }
            }

            times.Add(request.At);
        }

        return violations;
    }

    private static double Percentile(double[] sorted, double p) =>
        sorted.Length == 0 ? 0 : sorted[Math.Min(sorted.Length - 1, (int)(p * sorted.Length))];
}
