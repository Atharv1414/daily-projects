using System.Diagnostics;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using SmartCharging.Application.Persistence;
using SmartCharging.Domain;

namespace SmartCharging.Application.Services;

public sealed record Setpoint(string ChargerId, string? SessionId, double LimitKw, string Source, int? PlanVersion, DateTimeOffset SlotStart);

public sealed record StrategyComparison(DateTimeOffset HorizonStart, int Sessions, IReadOnlyList<ScheduleReport> Reports);

/// <summary>Builds the planning problem from live state, runs a strategy and publishes the plan chargers follow.</summary>
public sealed partial class PlanningService(
    ChargingStore store,
    IOptions<ChargingOptions> options,
    TimeProvider clock,
    ILogger<PlanningService> logger) : IDisposable
{
    private readonly ChargingOptions _options = options.Value;
    private readonly SemaphoreSlim _gate = new(1, 1);

    public async Task<(PlanningProblem Problem, bool[] FlexSlots)> BuildProblemAsync(string siteId, CancellationToken ct = default)
    {
        var site = await store.GetSiteAsync(siteId, ct);
        var start = Slots.Floor(clock.GetUtcNow());
        var slots = _options.HorizonSlots;
        var end = start + (Slots.Length * slots);
        var baseLoad = SyntheticMarket.BaseLoadKw(start, slots, Calderbrook.BaseLoadPeakKw, _options.ForecastSeed);
        var flex = await store.FlexEventsAsync(siteId, start, end, ct);
        var (headroom, flexSlots) = Headroom.Build(site, start, baseLoad, flex);
        var sessions = await store.ActiveSessionsAsync(siteId, ct);
        var demand = sessions
            .Select(s => Calderbrook.ToDemand(s.ToPlugIn(), start, s.DeliveredWh))
            .Select(d => d with { EndSlot = Math.Min(d.EndSlot, slots) })
            .ToList();
        var problem = new PlanningProblem(
            site,
            start,
            SyntheticMarket.Prices(start, slots, _options.ForecastSeed),
            SyntheticMarket.Carbon(start, slots, _options.ForecastSeed),
            headroom,
            demand,
            _options.CarbonPencePerKg);
        return (problem, flexSlots);
    }

    /// <summary>Plans and stores a new version. Runs for one site at a time so versions never interleave.</summary>
    public async Task<PlanRecord> ReplanAsync(string siteId, string? strategyName = null, CancellationToken ct = default)
    {
        var strategy = StrategyCatalogue.Find(strategyName ?? _options.DefaultStrategy);
        await _gate.WaitAsync(ct);
        try
        {
            var (problem, flexSlots) = await BuildProblemAsync(siteId, ct);
            var watch = Stopwatch.StartNew();
            var schedule = strategy.Plan(problem);
            watch.Stop();
            var violations = ScheduleValidator.Check(schedule);
            if (strategy is not UncontrolledStrategy && violations.Count > 0)
            {
                // Never publish a plan that would trip a breaker; keep the last good one and shout.
                LogRejected(logger, siteId, strategy.Name, violations[0].Detail);
                throw new InvalidOperationException($"Strategy '{strategy.Name}' produced an unsafe plan: {violations[0].Detail}");
            }

            var report = ScheduleReport.From(schedule, flexSlots);
            var plan = await store.SavePlanAsync(schedule, report, clock.GetUtcNow(), watch.Elapsed.TotalMilliseconds, ct);
            LogPlanned(logger, siteId, plan.Version, strategy.Name, problem.Sessions.Count, watch.Elapsed.TotalMilliseconds);
            return plan;
        }
        finally
        {
            _gate.Release();
        }
    }

    public async Task<StrategyComparison> CompareAsync(string siteId, CancellationToken ct = default)
    {
        var (problem, flexSlots) = await BuildProblemAsync(siteId, ct);
        var reports = StrategyCatalogue.All.Select(s => ScheduleReport.From(s.Plan(problem), flexSlots)).ToList();
        return new StrategyComparison(problem.HorizonStart, problem.Sessions.Count, reports);
    }

    /// <summary>
    /// The limit a charger should apply right now. With no active session it is 0; with a fresh plan it is the plan's value;
    /// with no plan or a stale one it falls back to an equal share of the feeder so the fuse is safe whatever happens.
    /// </summary>
    public async Task<Setpoint> SetpointAsync(string chargerId, CancellationToken ct = default)
    {
        var (charger, siteId) = await store.GetChargerAsync(chargerId, ct);
        var now = clock.GetUtcNow();
        var slotStart = Slots.Floor(now);
        var active = (await store.ActiveSessionsAsync(siteId, ct)).FirstOrDefault(s => s.ChargerId == chargerId);
        if (active is null)
        {
            return new Setpoint(chargerId, null, 0, "idle", null, slotStart);
        }

        var plan = await store.LatestPlanAsync(siteId, ct);
        if (plan is null || now - plan.CreatedAt > TimeSpan.FromMinutes(_options.PlanStaleAfterMinutes))
        {
            return new Setpoint(chargerId, active.Id, await FallbackKwAsync(siteId, charger, ct), plan is null ? "fallback:no-plan" : "fallback:stale-plan", plan?.Version, slotStart);
        }

        var slot = (int)Math.Round((slotStart - plan.HorizonStart).TotalMinutes / 30.0);
        if (slot < 0 || slot >= plan.Slots)
        {
            return new Setpoint(chargerId, active.Id, await FallbackKwAsync(siteId, charger, ct), "fallback:outside-horizon", plan.Version, slotStart);
        }

        var setpoints = await store.SetpointsAsync(plan.Id, active.Id, ct);
        var kw = setpoints.FirstOrDefault(s => s.Slot == slot)?.Kw ?? 0;
        return new Setpoint(chargerId, active.Id, Math.Round(kw, 2), "plan", plan.Version, slotStart);
    }

    private async Task<double> FallbackKwAsync(string siteId, Charger charger, CancellationToken ct)
    {
        var site = await store.GetSiteAsync(siteId, ct);
        var onFeeder = (await store.GetChargersAsync(siteId, ct)).Count(c => c.FeederId == charger.FeederId);
        var share = site.Feeder(charger.FeederId).CapacityKw / Math.Max(1, onFeeder);
        return Math.Round(Math.Min(charger.RatedKw, share), 2);
    }

    public async Task<FlexEvent> AddFlexEventAsync(string siteId, FlexEvent flex, ReplanRequests replans, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(flex);
        ArgumentNullException.ThrowIfNull(replans);
        var errors = new List<string>();
        if (flex.To <= flex.From)
        {
            errors.Add("to must be after from.");
        }

        if (flex.To - flex.From > TimeSpan.FromHours(12))
        {
            errors.Add("A flexibility window cannot exceed 12 hours.");
        }

        if (flex.ImportCapKw < 0)
        {
            errors.Add("importCapKw cannot be negative.");
        }

        if (flex.PoundsPerMwh is < 0 or > 10_000)
        {
            errors.Add("poundsPerMwh must be between 0 and 10,000.");
        }

        if (errors.Count > 0)
        {
            throw new ValidationException("The flexibility event is not valid.", errors);
        }

        _ = await store.GetSiteAsync(siteId, ct);
        await store.InsertFlexEventAsync(siteId, flex, ct);
        replans.Request(siteId);
        return flex;
    }

    public void Dispose() => _gate.Dispose();

    [LoggerMessage(Level = LogLevel.Information, Message = "Site {SiteId} plan v{Version} by {Strategy}: {Sessions} sessions in {Elapsed:F1} ms")]
    private static partial void LogPlanned(ILogger logger, string siteId, int version, string strategy, int sessions, double elapsed);

    [LoggerMessage(Level = LogLevel.Error, Message = "Site {SiteId}: {Strategy} plan rejected as unsafe ({Detail})")]
    private static partial void LogRejected(ILogger logger, string siteId, string strategy, string detail);
}
