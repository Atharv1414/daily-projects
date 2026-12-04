using System.Security.Claims;
using Microsoft.AspNetCore.Mvc;
using Screening.Api.Auth;
using Screening.Application.Cases;
using Screening.Application.Claims;
using Screening.Application.Payments;
using Screening.Application.Reports;
using Screening.Domain;

namespace Screening.Api.Endpoints;

public sealed record ChangeCase(int Version, string? Note);

public sealed record ProposeCase(int Version, CaseAction Action, string? Note);

public static class Endpoints
{
    public static void MapPayments(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/payments").WithTags("Payments");

        group.MapPost("/", async ([FromBody] SubmitPayment body, [FromHeader(Name = "Idempotency-Key")] string? key, PaymentService payments, CancellationToken ct) =>
        {
            var outcome = await payments.SubmitAsync(body, key, ct);
            var location = $"/payments/{outcome.PaymentId}";
            return outcome.Replayed ? Results.Ok(outcome) : Results.Created(location, outcome);
        }).RequireAuthorization(Policies.Submit).WithSummary("Screen a payment before it is sent. Safe to retry with the same Idempotency-Key.");

        group.MapGet("/{id:guid}", (Guid id, PaymentService payments, CancellationToken ct) => payments.GetAsync(id, ct))
            .RequireAuthorization(Policies.Read);

        app.MapPost("/cop/check", ([FromBody] CopCheck body, PaymentService payments, CancellationToken ct) => payments.CheckPayeeAsync(body, ct))
            .RequireAuthorization(Policies.Submit).WithTags("Payments").WithSummary("Confirmation of Payee name check.");
    }

    public static void MapCases(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/cases").WithTags("Cases");

        group.MapGet("/", (CaseStatus? status, CasePriority? priority, bool? overdue, int? page, int? pageSize, CaseService cases, CancellationToken ct) =>
            cases.ListAsync(new CaseFilter(status, priority, overdue ?? false, page ?? 1, pageSize ?? 25), ct))
            .RequireAuthorization(Policies.Read);

        group.MapGet("/{id:long}", (long id, CaseService cases, CancellationToken ct) => cases.GetAsync(id, ct)).RequireAuthorization(Policies.Read);

        group.MapPost("/{id:long}/assign", (long id, [FromBody] ChangeCase body, ClaimsPrincipal user, CaseService cases, CancellationToken ct) =>
            cases.AssignAsync(id, Actor(user), body.Version, ct)).RequireAuthorization(Policies.Investigate);

        group.MapPost("/{id:long}/propose", (long id, [FromBody] ProposeCase body, ClaimsPrincipal user, CaseService cases, CancellationToken ct) =>
            cases.ProposeAsync(id, Actor(user), body.Version, body.Action, body.Note, ct)).RequireAuthorization(Policies.Investigate);

        group.MapPost("/{id:long}/approve", (long id, [FromBody] ChangeCase body, ClaimsPrincipal user, CaseService cases, CancellationToken ct) =>
            cases.ApproveAsync(id, Actor(user), body.Version, ct)).RequireAuthorization(Policies.Approve);

        group.MapPost("/{id:long}/reject", (long id, [FromBody] ChangeCase body, ClaimsPrincipal user, CaseService cases, CancellationToken ct) =>
            cases.RejectAsync(id, Actor(user), body.Version, body.Note, ct)).RequireAuthorization(Policies.Approve);
    }

    public static void MapClaimsAndReports(this IEndpointRouteBuilder app)
    {
        app.MapPost("/claims", async ([FromBody] SubmitClaim body, ClaimsPrincipal user, ClaimService claims, CancellationToken ct) =>
        {
            var claim = await claims.CreateAsync(body, Actor(user), ct);
            return Results.Created($"/claims/{claim.Id}", claim);
        }).RequireAuthorization(Policies.Investigate).WithTags("Claims").WithSummary("Assess an APP scam reimbursement claim under the PSR rules.");

        app.MapGet("/claims/{id:long}", (long id, ClaimService claims, CancellationToken ct) => claims.GetAsync(id, ct))
            .RequireAuthorization(Policies.Read).WithTags("Claims");

        app.MapGet("/reports/summary", (DateTimeOffset? from, DateTimeOffset? to, ReportService reports, CancellationToken ct) =>
            reports.SummaryAsync(from, to, ct)).RequireAuthorization(Policies.Read).WithTags("Reports");
    }

    private static string Actor(ClaimsPrincipal user) => user.Identity?.Name ?? "unknown";
}
