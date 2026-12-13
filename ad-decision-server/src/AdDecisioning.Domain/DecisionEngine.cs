namespace AdDecisioning.Domain;

public sealed record EngineSettings(
    int MaxAdSecondsPerHour = 720,
    int ReservationTtlSeconds = 300,
    bool IncludeTrace = true,
    bool UseShadowPrices = true);

/// <summary>
/// Turns an ad request into a break. The pipeline is: shrink the break to the household's remaining
/// hourly ad load; filter every line item (policy, targeting, frequency, budget, pacing) recording
/// why each one dropped out; price scarce budgets with a shadow price; assemble the best pod; reserve budget for what was chosen; record the
/// break against the household. Thread-safe: shared state lives in the ledger and frequency store.
/// </summary>
public sealed class DecisionEngine(
    BudgetLedger ledger,
    FrequencyStore frequency,
    PacingController pacing,
    IPodAssembler assembler,
    EngineSettings settings)
{
    private readonly ShadowPricer _shadow = new(pacing.Curve);

    public EngineSettings Settings { get; } = settings;

    public ShadowPricer Shadow => _shadow;

    public IPodAssembler Assembler { get; } = assembler;

    public Decision Decide(AdRequest request, IReadOnlyList<LineItem> lines, string decisionId)
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentNullException.ThrowIfNull(lines);
        var now = request.At;
        var loadLeft = Math.Max(0, Settings.MaxAdSecondsPerHour - frequency.AdSecondsInLastHour(request.HouseholdId, now));
        var podSeconds = Math.Min(request.MaxPodSeconds, loadLeft);

        var trace = new List<CandidateTrace>(Settings.IncludeTrace ? lines.Count : 0);
        var candidates = new List<Candidate>();
        foreach (var line in lines)
        {
            var (candidate, rejection, ratio) = Consider(line, request, podSeconds);
            if (candidate is not null)
            {
                candidates.Add(candidate);
            }

            if (Settings.IncludeTrace)
            {
                trace.Add(new CandidateTrace(line.Id, line.Tier, rejection, ratio, candidate?.Value ?? 0));
            }
        }

        var picks = Assembler.Assemble(candidates, podSeconds, request.MaxSlots);
        var ordered = Order(picks);

        var placed = new List<PlacedAd>(ordered.Count);
        var expires = now.AddSeconds(Settings.ReservationTtlSeconds);
        var lost = new HashSet<string>(StringComparer.Ordinal);
        foreach (var (candidate, creative) in ordered)
        {
            var slot = placed.Count + 1;
            if (!ledger.TryReserve(ReservationKey(decisionId, slot), candidate.Line.Id, expires))
            {
                // Another request took the last impression between the filter and now.
                lost.Add(candidate.Line.Id);
                continue;
            }

            placed.Add(new PlacedAd(
                slot,
                candidate.Line.Id,
                candidate.Line.Advertiser,
                creative.Id,
                creative.DurationSeconds,
                candidate.Line.Tier,
                LengthFactor.Price(candidate.Line.CpmPence, creative.DurationSeconds)));
        }

        frequency.Record(request.HouseholdId, now, placed);

        if (Settings.IncludeTrace)
        {
            var chosen = placed.Select(p => p.LineItemId).ToHashSet(StringComparer.Ordinal);
            for (var i = 0; i < trace.Count; i++)
            {
                var t = trace[i];
                if (t.Rejected is null && !chosen.Contains(t.LineItemId))
                {
                    trace[i] = t with { Rejected = lost.Contains(t.LineItemId) ? Rejection.ReservationRace : Rejection.LostInOptimiser };
                }
            }
        }

        return new Decision(decisionId, request.RequestId, placed, podSeconds, placed.Sum(p => p.DurationSeconds), trace);
    }

    public static string ReservationKey(string decisionId, int slot) => $"{decisionId}:{slot}";

    private (Candidate? Candidate, Rejection? Rejection, double Ratio) Consider(LineItem line, AdRequest request, int podSeconds)
    {
        var rejection = Policy.Check(line, request);
        if (rejection is not null)
        {
            return (null, rejection, 0);
        }

        if (line.Cap is { } cap && frequency.Count(request.HouseholdId, line.Id, request.At, TimeSpan.FromMinutes(cap.WindowMinutes)) >= cap.MaxImpressions)
        {
            return (null, Rejection.FrequencyCapped, 0);
        }

        // Counted before budget and pacing: the shadow price needs the line's raw eligible supply.
        _shadow.RecordEligible(line.Id);
        if (!ledger.HasRoom(line.Id))
        {
            return (null, Rejection.BudgetExhausted, 0);
        }

        var committed = ledger.Committed(line.Id);
        var verdict = pacing.Evaluate(line, committed, request.At, request.RequestId);
        if (verdict.Throttled)
        {
            return (null, Rejection.PacingThrottled, verdict.Ratio);
        }

        var fits = line.Creatives.Where(c => c.DurationSeconds <= podSeconds).ToList();
        if (fits.Count == 0)
        {
            return (null, Rejection.NoCreativeFits, verdict.Ratio);
        }

        var value = (long)Math.Round(line.CpmPence * verdict.Boost);
        var shadow = Settings.UseShadowPrices ? _shadow.ShadowPrice(line, committed, request.At) : 0;
        return (new Candidate(line, fits, value, shadow), null, verdict.Ratio);
    }

    /// <summary>First-in-break buys lead, then tier, then price; ties break on line id for determinism.</summary>
    private static List<(Candidate Candidate, Creative Creative)> Order(IReadOnlyList<(Candidate Candidate, Creative Creative)> picks) =>
        picks
            .OrderByDescending(p => p.Candidate.Line.FirstInBreak)
            .ThenBy(p => p.Candidate.Line.Tier)
            .ThenByDescending(p => PodValue.Of(p.Candidate, p.Creative))
            .ThenBy(p => p.Candidate.Line.Id, StringComparer.Ordinal)
            .ToList();
}
