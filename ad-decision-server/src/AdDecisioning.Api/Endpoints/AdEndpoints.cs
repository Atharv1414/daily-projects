using System.Globalization;
using System.Security.Claims;
using AdDecisioning.Api.Auth;
using AdDecisioning.Application;
using AdDecisioning.Application.Persistence;
using AdDecisioning.Application.Services;
using AdDecisioning.Domain;

namespace AdDecisioning.Api.Endpoints;

public sealed record BeaconDto(string DecisionId, int Slot);

public sealed record BeaconBatchDto(IReadOnlyList<BeaconDto> Beacons);

public sealed record DecisionResponse(string DecisionId, string RequestId, IReadOnlyList<PlacedAd> Ads, int PodSecondsOffered, int PodSecondsFilled, IReadOnlyList<TraceDto>? Trace);

public sealed record TraceDto(string LineItemId, Tier Tier, string Outcome, double PacingRatio);

public sealed record LineItemResponse(LineItem LineItem, int Version);

public static class AdEndpoints
{
    public static IEndpointRouteBuilder MapAdServer(this IEndpointRouteBuilder app)
    {
        var v1 = app.MapGroup("/v1");

        v1.MapPost("/decisions", async (AdRequestDto request, bool? explain, ClaimsPrincipal user, DecisionService decisions, CancellationToken ct) =>
        {
            var d = await decisions.DecideAsync(request, ct);

            // The per-line trace reveals the whole campaign book, so only traffickers (previewing a break) see it.
            var trace = explain == true && user.IsInRole("trafficker")
                ? d.Trace.Select(t => new TraceDto(t.LineItemId, t.Tier, t.Rejected?.ToString() ?? "Placed", Math.Round(t.PacingRatio, 3))).ToList()
                : null;
            return Results.Ok(new DecisionResponse(d.DecisionId, d.RequestId, d.Ads, d.PodSecondsOffered, d.PodSecondsFilled, trace));
        }).RequireAuthorization(Policies.Player).WithName("Decide");

        v1.MapPost("/beacons", (BeaconBatchDto batch, BeaconService beacons) =>
        {
            ArgumentNullException.ThrowIfNull(batch);
            var accepted = beacons.Accept((batch.Beacons ?? []).Select(b => (b.DecisionId, b.Slot)).ToList());
            return Results.Accepted(value: new { accepted });
        }).RequireAuthorization(Policies.Player).WithName("Beacons");

        v1.MapGet("/decisions/{id}", async (string id, AdStore store, CancellationToken ct) =>
            await store.DecisionAsync(id, ct) is { } d ? Results.Ok(d) : Results.NotFound())
            .RequireAuthorization(Policies.Traffic);

        var lines = v1.MapGroup("/line-items");
        lines.MapGet("/", (LineItemService service) =>
            Results.Ok(service.List().Select(x => new LineItemResponse(x.Line, x.Version))))
            .RequireAuthorization(Policies.Read);

        lines.MapGet("/{id}", (string id, LineItemService service, HttpContext http) =>
        {
            var (line, version) = service.Get(id);
            http.Response.Headers.ETag = ETag(version);
            return Results.Ok(new LineItemResponse(line, version));
        }).RequireAuthorization(Policies.Read);

        lines.MapPost("/", async (LineItem line, LineItemService service, CancellationToken ct) =>
        {
            ArgumentNullException.ThrowIfNull(line);
            var version = await service.SaveAsync(line, null, ct);
            return Results.Created($"/v1/line-items/{line.Id}", new LineItemResponse(line, version));
        }).RequireAuthorization(Policies.Traffic);

        lines.MapPut("/{id}", async (string id, LineItem line, HttpContext http, LineItemService service, CancellationToken ct) =>
        {
            ArgumentNullException.ThrowIfNull(line);
            if (!string.Equals(id, line.Id, StringComparison.Ordinal))
            {
                throw new ValidationException("The line item is not valid.", ["id in the path and body must match."]);
            }

            var version = await service.SaveAsync(line, IfMatch(http), ct);
            http.Response.Headers.ETag = ETag(version);
            return Results.Ok(new LineItemResponse(line, version));
        }).RequireAuthorization(Policies.Traffic);

        lines.MapPost("/{id}/pause", async (string id, HttpContext http, LineItemService service, CancellationToken ct) =>
            Results.Ok(new { version = await service.SetActiveAsync(id, false, IfMatch(http), ct) }))
            .RequireAuthorization(Policies.Traffic);

        lines.MapPost("/{id}/resume", async (string id, HttpContext http, LineItemService service, CancellationToken ct) =>
            Results.Ok(new { version = await service.SetActiveAsync(id, true, IfMatch(http), ct) }))
            .RequireAuthorization(Policies.Traffic);

        v1.MapGet("/reports/delivery", async (ReportService reports, CancellationToken ct) => Results.Ok(await reports.DeliveryAsync(ct)))
            .RequireAuthorization(Policies.Read);

        return app;
    }

    private static string ETag(int version) => $"\"{version.ToString(CultureInfo.InvariantCulture)}\"";

    /// <summary>Updates must say which version they edit; a missing header is a 428-style validation error.</summary>
    private static int IfMatch(HttpContext http)
    {
        var raw = http.Request.Headers.IfMatch.ToString().Trim('"', ' ');
        return int.TryParse(raw, NumberStyles.None, CultureInfo.InvariantCulture, out var v)
            ? v
            : throw new ValidationException("Missing version.", ["send If-Match with the line item's current ETag."]);
    }
}
