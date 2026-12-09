using Microsoft.Extensions.Options;
using Mrp.Api.Auth;
using Mrp.Application;
using Mrp.Application.Persistence;
using Mrp.Application.Services;
using Mrp.Domain;

namespace Mrp.Api.Endpoints;

/// <summary>Item master, BOM questions and the inputs planners change between runs.</summary>
public static class MasterDataEndpoints
{
    public sealed record ItemView(string Code, string Description, Sourcing Sourcing, int LeadTimeDays, decimal OnHand, decimal Allocated, decimal SafetyStock, decimal UnitCost, string LotPolicy);

    public sealed record StockUpdate(decimal OnHand);

    public static IEndpointRouteBuilder MapMasterData(this IEndpointRouteBuilder app)
    {
        var read = app.MapGroup("/").RequireAuthorization(Policies.Read);
        var plan = app.MapGroup("/").RequireAuthorization(Policies.Plan);

        read.MapGet("/items", async (string? search, int? offset, int? limit, MrpStore store, IOptions<MrpOptions> options, CancellationToken ct) =>
        {
            var (o, l) = Paging.Clamp(offset, limit, options);
            var rows = await store.ItemsAsync(search, o, l + 1, ct);
            return Paging.Of([.. rows.Select(ToView)], o, l);
        }).WithName("ListItems");

        read.MapGet("/items/{code}/bom", async (string code, DateOnly? on, decimal? quantity, PlanningService planning, CancellationToken ct) =>
        {
            var graph = await planning.GraphAsync(ct);
            _ = graph.LowLevelCode(code);
            return graph.Explode(code, quantity ?? 1, on ?? planning.Settings.Start);
        }).WithName("ExplodeBom");

        read.MapGet("/items/{code}/where-used", async (string code, PlanningService planning, CancellationToken ct) =>
        {
            var graph = await planning.GraphAsync(ct);
            return new
            {
                Item = code,
                LowLevelCode = graph.LowLevelCode(code),
                Parents = graph.ParentsOf(code).Select(l => new { l.Parent, l.QuantityPer, l.EffectiveFrom, l.EffectiveTo }),
                EndItems = graph.EndItemsUsing(code),
            };
        }).WithName("WhereUsed");

        plan.MapPost("/demands", async (NewDemand request, DemandService demands, CancellationToken ct) =>
        {
            var demand = await demands.AddAsync(request, ct);
            return Results.Created($"/demands/{demand.Id}", demand);
        }).WithName("AddDemand");

        plan.MapDelete("/demands/{id}", async (string id, DemandService demands, CancellationToken ct) =>
        {
            await demands.DeleteAsync(id, ct);
            return Results.NoContent();
        }).WithName("DeleteDemand");

        plan.MapPut("/items/{code}/stock", async (string code, StockUpdate body, DemandService demands, CancellationToken ct) =>
        {
            await demands.SetStockAsync(code, body.OnHand, ct);
            return Results.NoContent();
        }).WithName("SetStock");

        return app;
    }

    private static ItemView ToView(Item i) =>
        new(i.Code, i.Description, i.Sourcing, i.LeadTimeDays, i.OnHand, i.Allocated, i.SafetyStock, i.UnitCost, i.Lot.Format());
}
