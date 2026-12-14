using System.Net.ServerSentEvents;
using System.Runtime.CompilerServices;
using System.Security.Claims;
using Microsoft.AspNetCore.Http.HttpResults;
using WardWatch.Api.Auth;
using WardWatch.Application.Persistence;
using WardWatch.Application.Services;
using WardWatch.Domain;

namespace WardWatch.Api.Endpoints;

public sealed record ObservationRequest(
    string MessageId,
    DateTimeOffset TakenAt,
    int? RespirationRate,
    int? Spo2,
    bool? OnOxygen,
    int? SystolicBp,
    int? Pulse,
    Consciousness? Consciousness,
    decimal? Temperature)
{
    public Observation ToObservation(string patientId, string source) =>
        new(MessageId, patientId, TakenAt, new Vitals(RespirationRate, Spo2, OnOxygen, SystolicBp, Pulse, Consciousness, Temperature), source);
}

public sealed record DeviceObservation(string PatientId, ObservationRequest Set);

public sealed record DeviceBatch(IReadOnlyList<DeviceObservation> Observations);

public sealed record ResolveRequest(string Note);

public sealed record ScaleRequest(Spo2Scale Scale);

public sealed record ScoreRequest(Vitals Vitals, Spo2Scale Scale = Spo2Scale.Scale1);

public sealed record PatientView(string Id, string Ward, string Bed, string Initials, Spo2Scale Scale, DateTimeOffset AdmittedAt, DateTimeOffset NextDueAt);

public sealed record StreamEvent(string Type, DateTimeOffset At, string PatientId, object Payload);

public static class WardEndpoints
{
    public static IEndpointRouteBuilder MapWardWatch(this IEndpointRouteBuilder app)
    {
        ArgumentNullException.ThrowIfNull(app);

        app.MapPost("/news2/score", (ScoreRequest request) => TypedResults.Ok(WardService.Score(request.Vitals, request.Scale)))
            .WithSummary("Score one set of vital signs (no patient, nothing stored).")
            .RequireAuthorization(Policies.Read);

        var patients = app.MapGroup("/patients").WithTags("Patients");
        patients.MapPost("/", async (AdmitRequest request, ClaimsPrincipal user, WardService ward, CancellationToken ct) =>
        {
            RequireAtLeast(user, Domain.Responder.NurseInCharge, "admit a patient to the board");
            var p = await ward.AdmitAsync(request, ct);
            return TypedResults.Created($"/patients/{p.Id}", View(p));
        }).RequireAuthorization(Policies.Clinician);

        patients.MapDelete("/{id}", async (string id, ClaimsPrincipal user, WardService ward, CancellationToken ct) =>
        {
            await ward.DischargeAsync(id, RoleOf(user), Name(user), ct);
            return TypedResults.NoContent();
        }).RequireAuthorization(Policies.Clinician);

        patients.MapPut("/{id}/spo2-scale", async (string id, ScaleRequest request, ClaimsPrincipal user, WardService ward, CancellationToken ct) =>
        {
            var events = await ward.SetScaleAsync(id, request.Scale, RoleOf(user), Name(user), ct);
            return TypedResults.Ok(events.Select(ToStream));
        }).RequireAuthorization(Policies.Clinician);

        patients.MapPost("/{id}/observations", async (string id, ObservationRequest request, ClaimsPrincipal user, WardService ward, CancellationToken ct) =>
        {
            var outcome = await ward.RecordAsync(request.ToObservation(id, $"manual:{Name(user)}"), ct);
            return outcome.Status switch
            {
                RecordStatus.Accepted => Results.Created($"/patients/{id}/chart", outcome),
                RecordStatus.Late => Results.Accepted($"/patients/{id}/chart", outcome),
                RecordStatus.Duplicate => Results.Ok(outcome),
                RecordStatus.Conflict => Results.Problem(string.Join("; ", outcome.Errors), statusCode: StatusCodes.Status409Conflict),
                RecordStatus.UnknownPatient => Results.Problem(string.Join("; ", outcome.Errors), statusCode: StatusCodes.Status404NotFound),
                _ => Results.ValidationProblem(new Dictionary<string, string[]> { ["observation"] = [.. outcome.Errors] }, statusCode: StatusCodes.Status422UnprocessableEntity),
            };
        }).RequireAuthorization(Policies.Clinician);

        patients.MapGet("/{id}/chart", async (string id, DateTimeOffset? since, WardStore store, CancellationToken ct) =>
            TypedResults.Ok(await store.ChartAsync(id, since, ct))).RequireAuthorization(Policies.Read);

        var ingest = app.MapGroup("/ingest").WithTags("Devices").RequireAuthorization(Policies.Device);
        ingest.MapPost("/observations", (DeviceBatch batch, ClaimsPrincipal user, IngestBuffer queue) =>
        {
            var status = queue.Enqueue(Name(user), batch.Observations.Select(o => o.Set.ToObservation(o.PatientId, $"device:{Name(user)}")).ToList());
            return TypedResults.Accepted($"/ingest/{status.Id}", status);
        });
        ingest.MapGet("/{batchId:guid}", Results<Ok<BatchStatus>, NotFound> (Guid batchId, IngestBuffer queue) =>
            queue.Status(batchId) is { } s ? TypedResults.Ok(s) : TypedResults.NotFound());

        var wards = app.MapGroup("/wards").WithTags("Wards").RequireAuthorization(Policies.Read);
        wards.MapGet("/", async (WardService ward, CancellationToken ct) => TypedResults.Ok(await ward.WardsAsync(ct)));
        wards.MapGet("/{ward}/board", async (string ward, WardService service, CancellationToken ct) => TypedResults.Ok(await service.BoardAsync(ward, ct)));
        wards.MapGet("/{ward}/response-audit", async (string ward, WardStore store, CancellationToken ct) => TypedResults.Ok(await store.ResponseAuditAsync(ward, ct)));
        wards.MapGet("/{ward}/events", (string ward, EventHub hub, CancellationToken ct) =>
            TypedResults.ServerSentEvents(Stream(hub, ward, ct)));

        var alerts = app.MapGroup("/alerts").WithTags("Alerts");
        alerts.MapPost("/{id:long}/acknowledge", async (long id, ClaimsPrincipal user, WardService ward, CancellationToken ct) =>
            TypedResults.Ok((await ward.AcknowledgeAsync(id, RoleOf(user), Name(user), ct)).Alert)).RequireAuthorization(Policies.Clinician);
        alerts.MapPost("/{id:long}/resolve", async (long id, ResolveRequest request, ClaimsPrincipal user, WardService ward, CancellationToken ct) =>
            TypedResults.Ok((await ward.ResolveAsync(id, RoleOf(user), Name(user), request.Note, ct)).Alert)).RequireAuthorization(Policies.Clinician);
        alerts.MapGet("/{id:long}/history", async (long id, WardStore store, CancellationToken ct) =>
            TypedResults.Ok(await store.AlertHistoryAsync(id, ct))).RequireAuthorization(Policies.Read);

        return app;
    }

    private static async IAsyncEnumerable<SseItem<StreamEvent>> Stream(EventHub hub, string ward, [EnumeratorCancellation] CancellationToken ct)
    {
        using var subscription = hub.Subscribe(ward);
        yield return new SseItem<StreamEvent>(new StreamEvent("connected", DateTimeOffset.UtcNow, string.Empty, ward), "connected");
        await foreach (var e in subscription.Reader.ReadAllAsync(ct))
        {
            var item = ToStream(e);
            yield return new SseItem<StreamEvent>(item, item.Type);
        }
    }

    private static StreamEvent ToStream(WardEvent e) => e switch
    {
        ObservationScored o => new("observation", o.At, o.PatientId, new { o.Observation.MessageId, o.Observation.TakenAt, o.Score.Total, o.Score.Risk, o.Score.Complete, o.Current }),
        AlertChanged a => new("alert", a.At, a.PatientId, new { a.Change, a.Detail, a.Alert }),
        ScaleChanged s => new("scale", s.At, s.PatientId, new { s.Scale, s.ChangedBy }),
        _ => new("unknown", e.At, e.PatientId, new { }),
    };

    private static PatientView View(PatientState p) => new(p.Id, p.Ward, p.Bed, p.Initials, p.Scale, p.AdmittedAt, p.NextDueAt);

    private static string Name(ClaimsPrincipal user) => user.Identity?.Name ?? "unknown";

    private static Responder RoleOf(ClaimsPrincipal user) =>
        Policies.ResponderOf(user) ?? throw new DomainException(DomainErrorKind.Forbidden, "Only clinical staff can do this.");

    private static void RequireAtLeast(ClaimsPrincipal user, Responder minimum, string action)
    {
        if (RoleOf(user) < minimum)
        {
            throw new DomainException(DomainErrorKind.Forbidden, $"Only {minimum} or above can {action}.");
        }
    }
}
