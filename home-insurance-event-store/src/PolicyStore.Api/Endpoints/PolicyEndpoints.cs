using System.Globalization;
using System.Security.Claims;
using System.Text.Json;
using PolicyStore.Api.Auth;
using PolicyStore.Application;
using PolicyStore.Application.Policies;
using PolicyStore.Application.Projections;
using PolicyStore.Application.Queries;
using PolicyStore.Application.Serialization;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Api.Endpoints;

public static class PolicyEndpoints
{
    public const string IdempotencyHeader = "Idempotency-Key";
    public const string PositionHeader = "X-Event-Position";
    public const string StaleHeader = "X-Read-Model-Stale";

    public static void MapPolicies(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/policies").WithTags("Policies");

        group.MapPost("/quotes", async (QuoteRequest body, HttpContext http, PolicyService service, CancellationToken ct) =>
        {
            var result = await service.QuoteAsync(body.ToCommand(), Context(http, pinVersion: false), ct);
            return Respond(http, result, created: true);
        }).RequireAuthorization(Policies.Underwrite);

        group.MapPost("/{id:guid}/bind", (Guid id, BindRequest body, HttpContext http, PolicyService service, CancellationToken ct) =>
            Run(http, service, id, new BindPolicy(body.Inception, body.Plan), ct)).RequireAuthorization(Policies.Underwrite);

        group.MapPost("/{id:guid}/adjustments", async (Guid id, AdjustRequest body, HttpContext http, PolicyService service, CancellationToken ct) =>
        {
            RiskAddress? risk = null;
            if (body.NewPostcode is not null || body.NewFloodRisk is not null)
            {
                var current = (await service.LoadAsync(id, ct: ct)).State.Risk ?? throw new PolicyNotFoundException(id);
                risk = current with { Postcode = body.NewPostcode ?? current.Postcode, FloodRisk = body.NewFloodRisk ?? current.FloodRisk };
            }

            var cover = new Cover(Money.FromPounds(body.BuildingsSumInsured), Money.FromPounds(body.ContentsSumInsured), Money.FromPounds(body.VoluntaryExcess), body.AccidentalDamage);
            return await Run(http, service, id, new AdjustCover(body.EffectiveDate, cover, risk, body.Reason ?? ""), ct);
        }).RequireAuthorization(Policies.Underwrite);

        group.MapPost("/{id:guid}/cancellation", (Guid id, CancelRequest body, HttpContext http, PolicyService service, CancellationToken ct) =>
            Run(http, service, id, new CancelPolicy(body.EffectiveDate, body.Reason ?? ""), ct)).RequireAuthorization(Policies.Underwrite);

        group.MapPost("/{id:guid}/renewal", (Guid id, HttpContext http, PolicyService service, CancellationToken ct) =>
            Run(http, service, id, new RenewPolicy(), ct)).RequireAuthorization(Policies.Underwrite);

        group.MapPost("/{id:guid}/claims", (Guid id, ClaimRequest body, HttpContext http, PolicyService service, CancellationToken ct) =>
            Run(http, service, id, new NotifyClaim(body.LossDate, body.Peril, Money.FromPounds(body.Reserve), body.Description ?? ""), ct)).RequireAuthorization(Policies.Claims);

        group.MapPost("/{id:guid}/claims/{claimId}/settlement", (Guid id, string claimId, SettleRequest body, HttpContext http, PolicyService service, CancellationToken ct) =>
            Run(http, service, id, new SettleClaim(claimId, Money.FromPounds(body.GrossLoss)), ct)).RequireAuthorization(Policies.Claims);

        group.MapPost("/{id:guid}/claims/{claimId}/withdrawal", (Guid id, string claimId, WithdrawRequest body, HttpContext http, PolicyService service, CancellationToken ct) =>
            Run(http, service, id, new WithdrawClaim(claimId, body.Reason ?? ""), ct)).RequireAuthorization(Policies.Claims);

        group.MapGet("/{id:guid}", async (Guid id, DateTimeOffset? asAt, HttpContext http, PolicyService service, CancellationToken ct) =>
        {
            var loaded = await service.LoadAsync(id, asAt, ct: ct);
            if (loaded.Version == 0)
            {
                throw new PolicyNotFoundException(id);
            }

            http.Response.Headers.ETag = $"\"{loaded.Version}\"";
            return Results.Ok(PolicyView.From(id, loaded.Version, loaded.State));
        }).RequireAuthorization(Policies.Read);

        group.MapGet("/{id:guid}/cover", async (Guid id, DateOnly on, PolicyService service, CancellationToken ct) =>
        {
            var loaded = await service.LoadAsync(id, ct: ct);
            if (loaded.Version == 0)
            {
                throw new PolicyNotFoundException(id);
            }

            var segment = loaded.State.CoverOn(on);
            return segment is null
                ? Results.Problem(statusCode: 404, detail: $"No cover in force on {on:yyyy-MM-dd}.", extensions: new Dictionary<string, object?> { ["code"] = "no-cover-on-date" })
                : Results.Ok(PolicyView.ToView(segment));
        }).RequireAuthorization(Policies.Read);

        group.MapGet("/{id:guid}/events", async (Guid id, SqliteEventStore store, EventSerializer serializer, CancellationToken ct) =>
        {
            var list = new List<HistoryEntry>();
            await foreach (var e in store.ReadStreamAsync(PolicyService.StreamId(id), ct: ct))
            {
                var actor = JsonDocument.Parse(e.Metadata).RootElement.GetProperty("actor").GetString() ?? "";
                list.Add(new HistoryEntry(e.Version, e.Position, e.Type, e.SchemaVersion, e.RecordedAt, actor, serializer.Deserialize(e)));
            }

            return list.Count == 0 ? throw new PolicyNotFoundException(id) : Results.Ok(list);
        }).RequireAuthorization(Policies.Read);

        group.MapGet("/", async (string? status, string? area, string? q, int? page, int? pageSize, long? minPosition,
            HttpContext http, PolicyQueries queries, ProjectionEngine engine, Microsoft.Extensions.Options.IOptions<PolicyStoreOptions> options, CancellationToken ct) =>
        {
            if (minPosition is { } position && !await engine.WaitForAsync(position, options.Value.ReadYourWritesTimeout, ct))
            {
                http.Response.Headers[StaleHeader] = "true";
            }

            return Results.Ok(await queries.ListAsync(new PolicyFilter(status, area, q, page ?? 1, pageSize ?? 25), ct));
        }).RequireAuthorization(Policies.Read);
    }

    public static void MapReports(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/reports").WithTags("Reports").RequireAuthorization(Policies.Read);
        group.MapGet("/written-premium", (PolicyQueries q, CancellationToken ct) => q.WrittenPremiumAsync(ct));
        group.MapGet("/claims-by-peril", (PolicyQueries q, CancellationToken ct) => q.ClaimsByPerilAsync(ct));
        group.MapGet("/area-performance", (int? minPolicies, PolicyQueries q, CancellationToken ct) => q.AreaPerformanceAsync(minPolicies ?? 1, ct));

        var admin = app.MapGroup("/admin/projections").WithTags("Admin").RequireAuthorization(Policies.Admin);
        admin.MapGet("/", (ProjectionEngine engine, CancellationToken ct) => engine.StatusAsync(ct));
        admin.MapPost("/{name}/rebuild", async (string name, ProjectionEngine engine, CancellationToken ct) =>
            Results.Ok(new { projection = name, eventsReplayed = await engine.RebuildAsync(name, ct) }));
    }

    private static async Task<IResult> Run(HttpContext http, PolicyService service, Guid id, IPolicyCommand command, CancellationToken ct) =>
        Respond(http, await service.ExecuteAsync(id, command, Context(http, pinVersion: true), ct), created: false);

    private static CommandContext Context(HttpContext http, bool pinVersion)
    {
        var actor = http.User.FindFirstValue(ClaimTypes.Name) ?? "unknown";
        var key = http.Request.Headers[IdempotencyHeader].ToString();
        int? expected = null;
        var ifMatch = http.Request.Headers.IfMatch.ToString().Trim().Trim('"');
        if (pinVersion && ifMatch.Length > 0)
        {
            expected = int.TryParse(ifMatch, NumberStyles.None, CultureInfo.InvariantCulture, out var v)
                ? v
                : throw new InputValidationException(new Dictionary<string, string[]> { ["If-Match"] = ["Use the ETag from the last read, e.g. \"3\"."] });
        }

        if (key.Length > 100)
        {
            throw new InputValidationException(new Dictionary<string, string[]> { [IdempotencyHeader] = ["At most 100 characters."] });
        }

        return new CommandContext(actor, key.Length == 0 ? null : key, expected, http.TraceIdentifier);
    }

    private static IResult Respond(HttpContext http, CommandResult result, bool created)
    {
        http.Response.Headers.ETag = $"\"{result.Version}\"";
        http.Response.Headers[PositionHeader] = result.Position.ToString(CultureInfo.InvariantCulture);
        var body = new CommandResponse(result.PolicyId, result.Version, result.Position, result.Duplicate,
            [.. result.Events.Select(e => new EventView(EventSerializer.Default.Serialize(e).Type, e))],
            PolicyView.From(result.PolicyId, result.Version, result.State));
        return created && !result.Duplicate ? Results.Created($"/policies/{result.PolicyId}", body) : Results.Ok(body);
    }
}
