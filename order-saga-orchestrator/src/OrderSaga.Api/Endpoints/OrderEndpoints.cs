using Microsoft.AspNetCore.Mvc;
using OrderSaga.Api.Auth;
using OrderSaga.Application.Engine;
using OrderSaga.Application.Persistence;
using OrderSaga.Application.Services;
using OrderSaga.Domain;

namespace OrderSaga.Api.Endpoints;

public static class OrderEndpoints
{
    public static IEndpointRouteBuilder MapOrderSaga(this IEndpointRouteBuilder app)
    {
        var orders = app.MapGroup("/orders").RequireAuthorization(Policies.Shop).WithTags("Orders");

        orders.MapPost("/", async ([FromHeader(Name = "Idempotency-Key")] string? key, OrderRequest request, OrderService service, CancellationToken ct) =>
        {
            var result = await service.PlaceAsync(key, request, ct);

            // A replay of the same key returns the original order with 200, so a retrying client cannot place it twice.
            return result.Created
                ? Results.Accepted($"/orders/{result.Order.Id}", result.Order)
                : Results.Ok(result.Order);
        })
        .WithSummary("Start a fulfilment saga for a checkout. Requires an Idempotency-Key header.");

        orders.MapGet("/{id:guid}", (Guid id, OrderService service, CancellationToken ct) => service.GetAsync(id, ct))
            .WithSummary("Current saga state for an order");

        orders.MapGet("/{id:guid}/timeline", (Guid id, OrderService service, CancellationToken ct) => service.TimelineAsync(id, ct))
            .WithSummary("Every try, outcome and decision, in order");

        orders.MapPost("/{id:guid}/cancel", async (Guid id, OrderService service, CancellationToken ct) =>
            Results.Accepted($"/orders/{id}", await service.CancelAsync(id, ct)))
            .WithSummary("Ask for cancellation. Accepted only before payment capture; the saga then compensates.");

        var ops = app.MapGroup("/ops").RequireAuthorization(Policies.Ops).WithTags("Operations");

        ops.MapGet("/sagas", (SagaStatus? status, DateTimeOffset? before, int? limit, OrderService service, CancellationToken ct) =>
            service.ListAsync(status, before, limit ?? 50, ct))
            .WithSummary("List sagas newest first; page with ?before=<createdAt of the last row>");

        ops.MapPost("/sagas/{id:guid}/resume", (Guid id, HttpContext http, OrderService service, CancellationToken ct) =>
            service.ResumeAsync(id, http.User.Identity?.Name ?? "unknown", ct))
            .WithSummary("Resume a stuck saga from where it stopped, with a fresh attempt budget");

        ops.MapGet("/stats", async (SagaStore store, EngineMetrics metrics, CancellationToken ct) => new
        {
            byStatus = (await store.CountsAsync(ct)).ToDictionary(c => c.Status.ToString(), c => c.Count),
            outcomes = (await store.OutcomeCountsAsync(ct)).Select(o => new { o.Action, o.Outcome, o.Count }),
            engine = metrics.Snapshot(),
        })
        .WithSummary("Counts by status, outcome tallies and in-process engine metrics");

        ops.MapGet("/invariants", (Database db, CancellationToken ct) => InvariantChecker.CheckAsync(db, ct))
            .WithSummary("Audit every finished saga against the participants' records");

        return app;
    }
}
