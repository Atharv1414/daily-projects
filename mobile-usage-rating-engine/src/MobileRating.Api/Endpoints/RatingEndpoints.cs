using MobileRating.Api.Auth;
using MobileRating.Application;
using MobileRating.Application.Pipeline;
using MobileRating.Application.Services;
using MobileRating.Domain;

namespace MobileRating.Api.Endpoints;

/// <summary>Request body for <c>POST /v1/usage</c>.</summary>
public sealed record UsageBatch(IReadOnlyList<UsageEvent> Events);

/// <summary>Request body for <c>PUT /v1/subscribers/{msisdn}</c>.</summary>
public sealed record SubscriberRequest(string PlanCode, DateOnly JoinedOn, decimal? SpendCap, bool PremiumOptIn);

public static class RatingEndpoints
{
    public const int MaxBatch = 5_000;

    public static IEndpointRouteBuilder MapRating(this IEndpointRouteBuilder app)
    {
        var v1 = app.MapGroup("/v1");

        v1.MapGet("/plans", () => PlanCatalogue.All).AllowAnonymous();

        v1.MapPut("/subscribers/{msisdn}", async (string msisdn, SubscriberRequest body, AccountService accounts, CancellationToken ct) =>
            TypedResults.Ok(await accounts.UpsertAsync(new Subscriber(msisdn, body.PlanCode, body.JoinedOn, body.SpendCap, body.PremiumOptIn), ct)))
            .RequireAuthorization(Policies.Bill);

        v1.MapPost("/usage", async (UsageBatch batch, RatingService rating, CancellationToken ct) =>
        {
            if (batch.Events is null || batch.Events.Count is 0 or > MaxBatch)
            {
                throw new ValidationException("Invalid batch", [$"events must contain 1-{MaxBatch} records"]);
            }

            return TypedResults.Ok(await rating.IngestAsync([.. batch.Events], ct));
        }).RequireAuthorization(Policies.Ingest);

        v1.MapPost("/usage/csv", async (HttpRequest request, IngestionPipeline pipeline, CancellationToken ct) =>
        {
            using var reader = new StreamReader(request.Body);
            var report = await pipeline.RunAsync(CsvUsageReader.ReadAsync(reader, ct), ct);
            return TypedResults.Ok(new
            {
                report.Rows,
                report.ParseErrors,
                report.Result.Accepted,
                report.Result.Duplicates,
                report.Result.LateRecords,
                report.Result.Rerates,
                Rejected = report.Result.Rejected.Take(100),
                RejectedTotal = report.Result.Rejected.Count,
                report.Batches,
                ElapsedMs = Math.Round(report.Elapsed.TotalMilliseconds),
            });
        }).RequireAuthorization(Policies.Ingest).Accepts<string>("text/csv");

        v1.MapGet("/subscribers/{msisdn}/balance", async (string msisdn, string? cycle, AccountService accounts, TimeProvider clock, CancellationToken ct) =>
            TypedResults.Ok(await accounts.GetBalanceAsync(msisdn, CycleOrCurrent(cycle, clock), ct)))
            .RequireAuthorization(Policies.Read);

        v1.MapGet("/subscribers/{msisdn}/usage", async (string msisdn, string? cycle, int? page, int? pageSize, AccountService accounts, TimeProvider clock, CancellationToken ct) =>
            TypedResults.Ok(await accounts.GetRatedAsync(msisdn, CycleOrCurrent(cycle, clock), page ?? 1, pageSize ?? 50, ct)))
            .RequireAuthorization(Policies.Read);

        v1.MapGet("/subscribers/{msisdn}/bills/{cycle}", async (string msisdn, string cycle, BillingService billing, CancellationToken ct) =>
            TypedResults.Ok(await billing.GetBillAsync(msisdn, BillingCycle.Parse(cycle), ct)))
            .RequireAuthorization(Policies.Read);

        v1.MapPost("/billing/cycles/{cycle}/close", async (string cycle, BillingService billing, CancellationToken ct) =>
            TypedResults.Ok(await billing.CloseCycleAsync(BillingCycle.Parse(cycle), ct)))
            .RequireAuthorization(Policies.Bill);

        return app;
    }

    private static BillingCycle CycleOrCurrent(string? cycle, TimeProvider clock) =>
        cycle is null ? BillingCycle.For(clock.GetUtcNow()) : BillingCycle.Parse(cycle);
}
