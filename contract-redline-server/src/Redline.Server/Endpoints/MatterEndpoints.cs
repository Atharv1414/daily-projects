using System.Security.Claims;
using Redline.Core.Crdt;
using Redline.Core.Review;
using Redline.Server.Matters;
using Redline.Server.Persistence;

namespace Redline.Server.Endpoints;

public sealed record CreateMatterRequest(string Title, string Draft, IReadOnlyList<Participant> Participants);

public sealed record JoinRequest(string Device, Dictionary<int, long>? Seen);

public sealed record DecisionRequest(Verdict Verdict, long Through);

public sealed record IssueRequest(string Label);

public sealed record TokenRequest(string User);

internal static class MatterEndpoints
{
    public static void MapRedline(this WebApplication app)
    {
        if (app.Environment.IsDevelopment())
        {
            // Stands in for the firm's identity provider. It does not exist outside Development.
            app.MapPost("/dev/token", (TokenRequest request, Tokens tokens) => string.IsNullOrWhiteSpace(request.User)
                ? throw new InvalidRequestException("Give a user name.")
                : Results.Ok(new { token = tokens.Issue(request.User) }));
        }

        app.MapGet("/health", () => Results.Ok(new { status = "ok" }));
        app.MapHub<NegotiationHub>("/hubs/negotiation");

        var matters = app.MapGroup("/matters").RequireAuthorization();

        matters.MapPost("/", async (CreateMatterRequest request, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
        {
            var matter = await service.CreateAsync(me.UserName(), request.Title, request.Draft, request.Participants ?? [], ct);
            return Results.Created($"/matters/{matter.Id}", matter);
        });

        matters.MapGet("/", async (ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            (await service.ListAsync(me.UserName(), ct)).Select(m => new { m.Id, m.Title, m.Party, m.Role }));

        matters.MapGet("/{id}", (string id, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            service.ReadAsync(id, me.UserName(), (matter, document) => new
            {
                matter,
                screenLength = document.Length,
                openChanges = document.Changes().Count(c => c.Status is ChangeStatus.Pending or ChangeStatus.Disputed or ChangeStatus.PartlyDecided),
                version = document.Version.Entries,
                fingerprint = document.Fingerprint(),
            }, ct));

        matters.MapPost("/{id}/join", (string id, JoinRequest request, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            service.JoinAsync(id, me.UserName(), request.Device, new VersionVector(request.Seen ?? []), ct));

        matters.MapPost("/{id}/ops", async (string id, List<Op> ops, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
        {
            var result = await service.SubmitAsync(id, me.UserName(), ops, ct);
            return Results.Json(result, statusCode: result.Refusal is null ? StatusCodes.Status200OK : StatusCodes.Status409Conflict);
        });

        matters.MapGet("/{id}/text", async (string id, string? view, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            Results.Text(await service.ReadAsync(id, me.UserName(), (_, document) => view switch
            {
                null or "redline" => RedlineRenderer.ToText(document.Segments()),
                "agreed" => document.AgreedText(),
                "proposed" => document.ProposedText(),
                _ => throw new InvalidRequestException("The view is redline, agreed or proposed."),
            }, ct)));

        matters.MapGet("/{id}/redline.html", async (string id, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            Html(await service.ReadAsync(id, me.UserName(), (matter, document) => RedlineRenderer.ToHtml(matter.Title, document.Segments()), ct)));

        matters.MapGet("/{id}/changes", async (string id, ChangeStatus? status, string? party, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            (await service.ReadAsync(id, me.UserName(), (_, document) => document.Changes(), ct))
                .Where(c => (status is null || c.Status == status) && (party is null || c.Party == party)));

        matters.MapPost("/{id}/changes/{change}/decision", (string id, string change, DecisionRequest request, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            OpId.TryParse(change, out var changeId)
                ? service.DecideAsync(id, me.UserName(), changeId, request.Through, request.Verdict, ct)
                : throw new InvalidRequestException("A change id looks like 3:120."));

        matters.MapGet("/{id}/checks", (string id, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            service.ReadAsync(id, me.UserName(), (_, document) => new
            {
                agreed = ContractChecks.Check(document.AgreedText()),
                introducedByOpenChanges = ContractChecks.Introduced(document.AgreedText(), document.ProposedText()),
            }, ct));

        MapVersions(matters);
        MapAudit(matters);
    }

    private static void MapVersions(RouteGroupBuilder matters)
    {
        matters.MapPost("/{id}/versions", async (string id, IssueRequest request, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
        {
            var version = await service.IssueAsync(id, me.UserName(), request.Label, ct);
            return Results.Created($"/matters/{id}/versions/{version.Number}", version);
        });

        matters.MapGet("/{id}/versions", (string id, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            service.VersionsAsync(id, me.UserName(), ct));

        matters.MapGet("/{id}/versions/{number:int}", async (string id, int number, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            Results.Text((await service.AtVersionAsync(id, me.UserName(), number, ct)).AgreedText()));

        matters.MapGet("/{id}/compare", async (string id, int from, int to, string? format, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
        {
            var before = await service.AtVersionAsync(id, me.UserName(), from, ct);
            var after = await service.AtVersionAsync(id, me.UserName(), to, ct);
            var parts = WordDiff.Compare(before.AgreedText(), after.AgreedText());
            return format == "html" ? Html(RedlineRenderer.ToHtml($"Version {from} to version {to}", parts)) : Results.Ok(parts);
        });
    }

    private static void MapAudit(RouteGroupBuilder matters)
    {
        matters.MapGet("/{id}/audit", async (string id, long? after, int? limit, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
        {
            var page = await service.AuditAsync(id, me.UserName(), after ?? 0, limit ?? 100, ct);
            return new { items = page.Select(o => new { o.Seq, o.Author, o.ReceivedAt, op = o.Read(), o.Hash }), next = page.Count > 0 ? page[^1].Seq : (long?)null };
        });

        matters.MapGet("/{id}/audit/verify", (string id, ClaimsPrincipal me, MatterService service, CancellationToken ct) =>
            service.VerifyAsync(id, me.UserName(), ct));
    }

    private static IResult Html(string html) => Results.Content(html, "text/html; charset=utf-8");
}
