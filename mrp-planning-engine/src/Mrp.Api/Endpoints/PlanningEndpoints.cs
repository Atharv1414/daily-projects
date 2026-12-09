using Microsoft.Extensions.Options;
using Mrp.Api.Auth;
using Mrp.Application;
using Mrp.Application.Persistence;
using Mrp.Application.Services;
using Mrp.Domain;

namespace Mrp.Api.Endpoints;

/// <summary>Running MRP and reading its results.</summary>
public static class PlanningEndpoints
{
    public sealed record RunRequest(RunMode Mode = RunMode.Regenerative);

    public sealed record GridView(string Item, int LowLevelCode, decimal StartingAvailable, decimal SafetyStock, IReadOnlyList<GridColumn> Weeks);

    public sealed record GridColumn(DateOnly WeekOf, decimal Gross, decimal ScheduledReceipts, decimal ProjectedAvailable, decimal NetRequirement, decimal PlannedReceipt, decimal PlannedRelease);

    public static IEndpointRouteBuilder MapPlanning(this IEndpointRouteBuilder app)
    {
        var read = app.MapGroup("/runs").RequireAuthorization(Policies.Read);
        var plan = app.MapGroup("/runs").RequireAuthorization(Policies.Plan);

        plan.MapPost("/", async (RunRequest? request, PlanningService planning, CancellationToken ct) =>
        {
            var run = await planning.RunAsync(request?.Mode ?? RunMode.Regenerative, ct);
            return Results.Created($"/runs/{run.Id}", run);
        }).WithName("RunMrp");

        read.MapGet("/", (MrpStore store, CancellationToken ct) => store.RunsAsync(null, 20, ct)).WithName("ListRuns");

        read.MapGet("/{runId:long}", async (long runId, MrpStore store, CancellationToken ct) =>
            await store.RunAsync(runId, ct) ?? throw new NotFoundException($"No run {runId}.")).WithName("GetRun");

        read.MapGet("/{runId:long}/planned-orders", async (long runId, string? item, Sourcing? sourcing, bool? pastDue, int? offset, int? limit, MrpStore store, IOptions<MrpOptions> options, CancellationToken ct) =>
        {
            _ = await store.RunAsync(runId, ct) ?? throw new NotFoundException($"No run {runId}.");
            var (o, l) = Paging.Clamp(offset, limit, options);
            return Paging.Of(await store.PlannedOrdersAsync(runId, item, sourcing, pastDue, o, l + 1, ct), o, l);
        }).WithName("ListPlannedOrders");

        read.MapGet("/{runId:long}/messages", async (long runId, ExceptionKind? kind, string? item, int? offset, int? limit, MrpStore store, IOptions<MrpOptions> options, CancellationToken ct) =>
        {
            _ = await store.RunAsync(runId, ct) ?? throw new NotFoundException($"No run {runId}.");
            var (o, l) = Paging.Clamp(offset, limit, options);
            return Paging.Of(await store.MessagesAsync(runId, kind, item, o, l + 1, ct), o, l);
        }).WithName("ListMessages");

        read.MapGet("/{runId:long}/records/{item}", (long runId, string item, PlanningService planning) =>
        {
            var p = planning.Record(runId, item);
            var settings = planning.Latest(runId).Result.Settings;
            var columns = Enumerable.Range(0, settings.Weeks).Select(w => new GridColumn(
                settings.BucketStart(w), p.Gross[w], p.ScheduledReceipts[w], p.ProjectedAvailable[w], p.NetRequirements[w], p.PlannedReceipts[w], p.PlannedReleases[w]));
            return new GridView(p.Item, p.LowLevelCode, p.StartingAvailable, p.SafetyStock, [.. columns]);
        }).WithName("GetRecord");

        read.MapGet("/{runId:long}/pegging/{supplyId}", (long runId, string supplyId, PlanningService planning) =>
            planning.Pegging(runId, supplyId)).WithName("GetPegging");

        read.MapGet("/{runId:long}/capacity", (long runId, string? workCentre, bool? overloaded, PlanningService planning) =>
            planning.Capacity(runId, workCentre, overloaded ?? false)).WithName("GetCapacity");

        plan.MapPost("/{runId:long}/planned-orders/{orderId}/firm", async (long runId, string orderId, MrpStore store, CancellationToken ct) =>
            await store.FirmAsync(runId, orderId, ct)).WithName("FirmPlannedOrder");

        return app;
    }
}
