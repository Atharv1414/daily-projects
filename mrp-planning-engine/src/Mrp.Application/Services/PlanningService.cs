using System.Diagnostics;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using Mrp.Application.Persistence;
using Mrp.Domain;

namespace Mrp.Application.Services;

/// <summary>The latest run kept in memory, so grids, pegging and capacity can be served without replanning.</summary>
public sealed record LatestPlan(long RunId, long InputVersion, PlanningInputs Inputs, MrpResult Result);

/// <summary>
/// Runs MRP and answers questions about the result. Runs are serialised by a single-entry gate:
/// MRP is a batch process and two overlapping runs would only race each other to the database.
/// </summary>
public sealed partial class PlanningService(
    MrpStore store,
    MrpEngine engine,
    RoughCutCapacity capacity,
    IOptions<MrpOptions> options,
    TimeProvider clock,
    ILogger<PlanningService> logger) : IDisposable
{
    private readonly SemaphoreSlim _gate = new(1, 1);
    private LatestPlan? _latest;

    public PlanningSettings Settings
    {
        get
        {
            var o = options.Value;
            return new PlanningSettings(o.PlanningStart, o.HorizonWeeks, o.RescheduleInWeeks, o.RescheduleOutDampingWeeks, o.ForecastConsumption);
        }
    }

    /// <summary>Runs MRP. A net-change request quietly becomes regenerative if there is no usable previous plan.</summary>
    public async Task<RunSummary> RunAsync(RunMode requested, CancellationToken ct = default)
    {
        await _gate.WaitAsync(ct);
        try
        {
            var started = clock.GetUtcNow();
            var (inputs, version) = await store.LoadAsync(Settings, ct);
            var previous = _latest;
            IReadOnlyCollection<string>? changed = null;
            if (requested == RunMode.NetChange && previous is not null)
            {
                changed = await store.ChangedItemsAsync(previous.InputVersion, ct);
            }

            var sw = Stopwatch.StartNew();
            var result = changed is null ? engine.Run(inputs) : engine.Run(inputs, previous!.Result, changed);
            var elapsed = sw.Elapsed.TotalMilliseconds;
            var runId = await store.SaveRunAsync(result, version, started, elapsed, ct);
            _latest = new LatestPlan(runId, version, inputs, result);
            LogRun(logger, runId, result.Mode, result.ItemsReplanned, result.PlannedOrders.Count, elapsed);
            return (await store.RunAsync(runId, ct))!;
        }
        finally
        {
            _gate.Release();
        }
    }

    /// <summary>The in-memory plan, or 404 if MRP has not run since start-up or the id is not the latest.</summary>
    public LatestPlan Latest(long runId)
    {
        var latest = _latest ?? throw new NotFoundException("MRP has not been run since the service started.");
        return latest.RunId == runId
            ? latest
            : throw new NotFoundException($"Run {runId} is not the latest (run {latest.RunId}); grids, pegging and capacity are kept for the latest run only.");
    }

    public ItemPlan Record(long runId, string item) =>
        Latest(runId).Result.Plans.TryGetValue(item, out var plan) ? plan : throw new NotFoundException($"No item {item}.");

    public IReadOnlyList<PegChain> Pegging(long runId, string supplyId)
    {
        var latest = Latest(runId);
        var chains = latest.Result.Trace(supplyId);
        return chains.Count > 0 || latest.Result.PlannedOrders.Any(o => o.Id == supplyId)
            ? chains
            : throw new NotFoundException($"No pegging for {supplyId} in run {runId}.");
    }

    public IReadOnlyList<CapacityRow> Capacity(long runId, string? workCentre, bool overloadedOnly)
    {
        var latest = Latest(runId);
        return [.. capacity.Compute(latest.Result, latest.Inputs.WorkCentres, latest.Inputs.Routings)
            .Where(r => workCentre is null || r.WorkCentre == workCentre)
            .Where(r => !overloadedOnly || r.Overloaded)];
    }

    /// <summary>The product structure from the latest plan, or straight from the database before the first run.</summary>
    public async Task<BomGraph> GraphAsync(CancellationToken ct = default)
    {
        var inputs = _latest?.Inputs ?? (await store.LoadAsync(Settings, ct)).Inputs;
        return new BomGraph([.. inputs.Items.Select(i => i.Code)], inputs.Bom);
    }

    public void Dispose() => _gate.Dispose();

    [LoggerMessage(Level = LogLevel.Information, Message = "MRP run {RunId} ({Mode}): replanned {Items} items, {Orders} planned orders in {Elapsed:0.0} ms")]
    private static partial void LogRun(ILogger logger, long runId, RunMode mode, int items, int orders, double elapsed);
}
