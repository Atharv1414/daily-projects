using System.Security.Claims;
using Safeguarding.Application;
using Safeguarding.Application.Services;
using Safeguarding.Domain.Matching;

namespace Safeguarding.Api;

public sealed record ProposeMatch(IReadOnlyList<long> CashIds, IReadOnlyList<long> BankIds, string Reason);

public sealed record Decision(bool Approve);

/// <summary>Amounts are whole pence in every response, so no client has to guess about rounding.</summary>
public sealed record PositionView(
    DateOnly Day, int Version, long OwedPence, long OverdrawnPence, long CashbookPence, long BankPence,
    long ReceiptsNotBankedPence, long PaymentsNotLeftPence, long UnexplainedCreditsPence, long UnexplainedDebitsPence,
    long ResourcePence, long SurplusPence, long ShortfallPence, string InputDigest, string RunBy, string RunAt)
{
    public static PositionView From(RunSummary run)
    {
        var p = run.Position;
        return new PositionView(
            run.Day, run.Version, p.Requirement.Owed, p.Requirement.Overdrawn, p.CashbookBalance, p.BankBalance,
            p.ReceiptsNotBanked, p.PaymentsNotLeft, p.UnexplainedCredits, p.UnexplainedDebits, p.Resource, p.Surplus,
            p.Shortfall, run.InputDigest, run.RunBy, run.RunAt);
    }
}

public sealed record Page<T>(IReadOnlyList<T> Items, int Total, int PageNumber, int PageSize);

public static class Endpoints
{
    private const int LargestFile = 50 * 1024 * 1024;
    private const int LargestPage = 200;

    public static void MapSafeguarding(this WebApplication app)
    {
        var files = app.MapGroup("/files").RequireAuthorization(Roles.Operator);
        files.MapPost("/statement", async (HttpRequest request, ClaimsPrincipal user, ImportService imports, CancellationToken stop) =>
            Receipt(imports.Statement(await Body(request, stop), Name(user))));
        files.MapPost("/cashbook/{day}", async (DateOnly day, string name, HttpRequest request, ClaimsPrincipal user, ImportService imports, CancellationToken stop) =>
            Receipt(imports.Cashbook(day, name, await Body(request, stop), Name(user))));
        files.MapPost("/ledger/{day}", async (DateOnly day, string name, HttpRequest request, ClaimsPrincipal user, ImportService imports, CancellationToken stop) =>
            Receipt(imports.Ledger(day, name, await Body(request, stop), Name(user))));

        app.MapPost("/runs/{day}", (DateOnly day, ClaimsPrincipal user, ReconciliationService service) =>
            PositionView.From(service.Run(day, Name(user)))).RequireAuthorization(Roles.Operator);

        var runs = app.MapGroup("/runs/{day}").RequireAuthorization();
        runs.MapGet("/", (DateOnly day, int? version, ReconciliationService service) =>
            PositionView.From(service.Get(day, version)));
        runs.MapGet("/versions", (DateOnly day, ReconciliationService service) =>
            service.History(day).Select(PositionView.From));
        runs.MapGet("/report", (DateOnly day, ReconciliationService service) =>
        {
            var (items, total) = service.Breaks(day, null, 0, 1, 25);
            return Results.Text(
                DayReport.Markdown(service.Get(day), service.MatchesByRule(day), items, total), "text/markdown; charset=utf-8");
        });
        runs.MapGet("/breaks", (
            DateOnly day, ReconciliationService service, BreakKind? kind, int minAge = 0, int page = 1, int pageSize = 50) =>
        {
            if (page < 1 || pageSize is < 1 or > LargestPage)
            {
                throw SafeguardingException.Invalid($"Pages start at 1 and hold up to {LargestPage} items.");
            }
            var (items, total) = service.Breaks(day, kind, minAge, page, pageSize);
            return new Page<Break>(items, total, page, pageSize);
        });

        var matches = app.MapGroup("/matches").RequireAuthorization(Roles.Analyst);
        matches.MapPost("/", (ProposeMatch body, ClaimsPrincipal user, ManualMatchService service) =>
        {
            var match = service.Propose(body.CashIds ?? [], body.BankIds ?? [], body.Reason ?? "", Name(user));
            return Results.Created($"/matches/{match.Id}", match);
        });
        matches.MapPost("/{id:long}/decision", (long id, Decision body, ClaimsPrincipal user, ManualMatchService service) =>
            service.Decide(id, body.Approve, Name(user)));

        app.MapGet("/health", () => Results.Ok(new { status = "ok" }));
    }

    /// <summary>201 the first time, 200 when the same file comes again: a job that retries needs no special case.</summary>
    private static IResult Receipt(ImportReceipt receipt) =>
        receipt.AlreadyHeld ? Results.Ok(receipt) : Results.Json(receipt, statusCode: StatusCodes.Status201Created);

    private static string Name(ClaimsPrincipal user) => user.Identity!.Name!;

    private static async Task<byte[]> Body(HttpRequest request, CancellationToken stop)
    {
        if (request.ContentLength > LargestFile)
        {
            throw SafeguardingException.Invalid("Files can be up to 50 MB.");
        }
        using var buffer = new MemoryStream();
        await request.Body.CopyToAsync(buffer, stop);
        return buffer.Length > 0 ? buffer.ToArray() : throw SafeguardingException.Invalid("The file is empty.");
    }
}
