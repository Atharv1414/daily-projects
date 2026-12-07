using SmartCharging.Api.Auth;
using SmartCharging.Application.Persistence;
using SmartCharging.Application.Services;
using SmartCharging.Domain;

namespace SmartCharging.Api.Endpoints;

public sealed record FlexEventRequest(string Id, DateTimeOffset From, DateTimeOffset To, double ImportCapKw, decimal PoundsPerMwh);

public sealed record SessionView(
    string Id,
    string ChargerId,
    string FeederId,
    string VehicleRef,
    Priority Priority,
    DateTimeOffset PluggedInAt,
    DateTimeOffset DepartsAt,
    double RequestedKwh,
    double FloorKwh,
    double DeliveredKwh,
    double MaxKw,
    string Status)
{
    public static SessionView From(SessionRecord s) => new(
        s.Id, s.ChargerId, s.FeederId, s.VehicleRef, s.Priority, s.PluggedInAt, s.DepartsAt,
        s.RequestedWh / 1000.0, s.FloorWh / 1000.0, s.DeliveredWh / 1000.0, s.MaxKw, s.Status);
}

public sealed record PlanView(int Version, string Strategy, DateTimeOffset CreatedAt, DateTimeOffset HorizonStart, int Slots, double ElapsedMs, ScheduleReport Report, IReadOnlyList<SessionProfile> Profiles);

/// <summary>A session's planned power per slot: the shape an OCPP charging profile would carry.</summary>
public sealed record SessionProfile(string SessionId, IReadOnlyList<ProfilePeriod> Periods);

public sealed record ProfilePeriod(int Slot, DateTimeOffset StartsAt, double LimitKw);

public static class ChargingEndpoints
{
    public static IEndpointRouteBuilder MapCharging(this IEndpointRouteBuilder app)
    {
        var sites = app.MapGroup("/sites/{siteId}").WithTags("Sites");
        sites.MapGet("/", async (string siteId, ChargingStore store, CancellationToken ct) =>
        {
            var site = await store.GetSiteAsync(siteId, ct);
            var chargers = await store.GetChargersAsync(siteId, ct);
            return Results.Ok(new { site, chargers });
        }).RequireAuthorization(Policies.Read);

        sites.MapGet("/sessions", async (string siteId, ChargingStore store, CancellationToken ct) =>
            Results.Ok((await store.ActiveSessionsAsync(siteId, ct)).Select(SessionView.From)))
            .RequireAuthorization(Policies.Read);

        sites.MapPost("/plans", async (string siteId, string? strategy, PlanningService planning, ChargingStore store, CancellationToken ct) =>
        {
            var plan = await planning.ReplanAsync(siteId, strategy, ct);
            return Results.Created($"/sites/{siteId}/plans/latest", await ToViewAsync(plan, store, ct));
        }).RequireAuthorization(Policies.Operate);

        sites.MapGet("/plans/latest", async (string siteId, ChargingStore store, CancellationToken ct) =>
        {
            _ = await store.GetSiteAsync(siteId, ct);
            var plan = await store.LatestPlanAsync(siteId, ct);
            return plan is null ? Results.NotFound() : Results.Ok(await ToViewAsync(plan, store, ct));
        }).RequireAuthorization(Policies.Read);

        sites.MapGet("/compare", async (string siteId, PlanningService planning, CancellationToken ct) =>
            Results.Ok(await planning.CompareAsync(siteId, ct)))
            .RequireAuthorization(Policies.Read);

        sites.MapPost("/flex-events", async (string siteId, FlexEventRequest body, PlanningService planning, ReplanRequests replans, CancellationToken ct) =>
        {
            var flex = await planning.AddFlexEventAsync(siteId, new FlexEvent(body.Id, body.From, body.To, body.ImportCapKw, body.PoundsPerMwh), replans, ct);
            return Results.Created($"/sites/{siteId}/flex-events/{flex.Id}", flex);
        }).RequireAuthorization(Policies.Operate);

        var sessions = app.MapGroup("/sessions").WithTags("Sessions");
        sessions.MapPost("/", async (StartSessionRequest body, SessionService service, CancellationToken ct) =>
        {
            var s = await service.StartAsync(body, ct);
            return Results.Created($"/sessions/{s.Id}", SessionView.From(s));
        }).RequireAuthorization(Policies.ChargePoint);

        sessions.MapGet("/{sessionId}", async (string sessionId, ChargingStore store, CancellationToken ct) =>
            Results.Ok(SessionView.From(await store.GetSessionAsync(sessionId, ct))))
            .RequireAuthorization(Policies.Read);

        sessions.MapPost("/{sessionId}/meter-values", async (string sessionId, MeterReading body, SessionService service, CancellationToken ct) =>
        {
            var outcome = await service.RecordMeterAsync(sessionId, body, ct);
            return Results.Ok(new { outcome.Duplicate, DeliveredKwh = outcome.DeliveredWh / 1000.0 });
        }).RequireAuthorization(Policies.ChargePoint);

        sessions.MapPost("/{sessionId}/stop", async (string sessionId, SessionService service, CancellationToken ct) =>
            Results.Ok(SessionView.From(await service.StopAsync(sessionId, ct))))
            .RequireAuthorization(Policies.ChargePoint);

        app.MapGet("/chargers/{chargerId}/setpoint", async (string chargerId, PlanningService planning, CancellationToken ct) =>
            Results.Ok(await planning.SetpointAsync(chargerId, ct)))
            .WithTags("Chargers")
            .RequireAuthorization(Policies.ChargePoint);

        return app;
    }

    private static async Task<PlanView> ToViewAsync(PlanRecord plan, ChargingStore store, CancellationToken ct)
    {
        var points = await store.SetpointsAsync(plan.Id, ct: ct);
        var profiles = points
            .GroupBy(p => p.SessionId, StringComparer.Ordinal)
            .Select(g => new SessionProfile(g.Key, g.Select(p => new ProfilePeriod(p.Slot, plan.HorizonStart + (Slots.Length * p.Slot), Math.Round(p.Kw, 2))).ToList()))
            .ToList();
        return new PlanView(plan.Version, plan.Strategy, plan.CreatedAt, plan.HorizonStart, plan.Slots, Math.Round(plan.ElapsedMs, 2), plan.Report, profiles);
    }
}
