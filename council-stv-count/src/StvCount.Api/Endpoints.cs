using System.Security.Claims;
using StvCount.Application;

namespace StvCount.Api;

public static class Endpoints
{
    private const int LargestPage = 200;

    public static void MapCounting(this IEndpointRouteBuilder app)
    {
        var contests = app.MapGroup("/contests").RequireAuthorization();

        contests.MapPost("/", (ContestRequest request, ContestService service, ClaimsPrincipal user) =>
        {
            var contest = service.Create(Who(user), request.ToDomain());
            return Results.Created($"/contests/{contest.Id}", contest);
        }).RequireAuthorization(Roles.ReturningOfficer);

        contests.MapGet("/{id:long}", (long id, ContestService service) => service.Get(id));

        contests.MapGet("/{id:long}/progress", (long id, ContestService service) => service.GetProgress(id));

        contests.MapPost("/{id:long}/batches", (long id, ScannedBatch batch, BatchIntake intake, ClaimsPrincipal user) =>
        {
            var receipt = intake.Receive(Who(user), id, batch);
            return receipt.AlreadyReceived ? Results.Ok(receipt) : Results.Created($"/contests/{id}/progress", receipt);
        }).RequireAuthorization(Roles.Scanner);

        contests.MapGet("/{id:long}/doubtful", (long id, Adjudication service, ClaimsPrincipal user, int limit = 50) =>
            service.Queue(id, Who(user), user.IsInRole(Roles.ReturningOfficer), Math.Clamp(limit, 1, LargestPage)))
            .RequireAuthorization("rules-on-papers");

        contests.MapPost(
            "/{id:long}/papers/{paper}/rulings",
            (long id, string paper, RulingRequest request, Adjudication service, ContestService contestService, ClaimsPrincipal user) =>
                new { Outcome = service.Rule(Who(user), user.IsInRole(Roles.ReturningOfficer), id, paper, request.ToDomain(contestService.Get(id))) })
            .RequireAuthorization("rules-on-papers");

        contests.MapPost("/{id:long}/counts", (long id, Counting counting, ContestService service, ClaimsPrincipal user) =>
            CountResponse.From(service.Get(id), counting.Count(Who(user), id))).RequireAuthorization(Roles.ReturningOfficer);

        contests.MapPost("/{id:long}/lots", (long id, LotRequest lot, Counting counting, ContestService service, ClaimsPrincipal user) =>
        {
            var contest = service.Get(id);
            return CountResponse.From(contest, counting.RecordLot(Who(user), id, Names.Position(contest, lot.Candidate)));
        }).RequireAuthorization(Roles.ReturningOfficer);

        contests.MapPost("/{id:long}/declaration", (long id, Counting counting, ClaimsPrincipal user) =>
            Published(counting.Declare(Who(user), id))).RequireAuthorization(Roles.ReturningOfficer);

        contests.MapGet("/{id:long}/audit", (long id, AuditLog audit) =>
        {
            var broken = audit.FirstBrokenEntry(id);
            return new AuditResponse(broken is null, broken, audit.Entries(id));
        }).RequireAuthorization(Roles.ReturningOfficer);

        var results = app.MapGroup("/results").AllowAnonymous();
        results.MapGet("/{id:long}", (long id, Counting counting) => Published(counting.Result(id)));
        results.MapGet("/{id:long}/papers.blt", (long id, Counting counting) => Results.Text(counting.PublishedPapers(id)));
        app.MapGet("/health", () => new { Status = "ok" }).AllowAnonymous();
    }

    private static string Who(ClaimsPrincipal user) => user.Identity?.Name ?? throw new InvalidOperationException("Not signed in.");

    private static ResultResponse Published(Declaration d) => new(
        d.Contest.Council, d.Contest.Ward, d.Contest.Seats, CountResponse.From(d.Contest, d.Run),
        d.Rejected.ToDictionary(r => r.Ground, r => r.Papers));
}
