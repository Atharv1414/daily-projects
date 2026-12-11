using System.Globalization;
using Timetabling.Api.Auth;
using Timetabling.Application;
using Timetabling.Application.Persistence;
using Timetabling.Application.Services;
using Timetabling.Domain;

namespace Timetabling.Api.Endpoints;

public sealed record CoverRequest(IReadOnlyList<string> Absent);

public sealed record CoverResponse(string Date, int TimetableVersion, int Cost, int SupplyNeeded, IReadOnlyList<CoverAssignment> Assignments);

public sealed record TimetableResponse(TimetableVersion Version, IReadOnlyList<Placement> Placements);

public sealed record MovedActivity(string ActivityId, string From, string To);

public static class TimetablingEndpoints
{
    public static IEndpointRouteBuilder MapTimetabling(this IEndpointRouteBuilder app)
    {
        ArgumentNullException.ThrowIfNull(app);
        var schools = app.MapGroup("/schools/{schoolId}").RequireAuthorization(Policies.Read);

        schools.MapPut("/", async (string schoolId, Problem problem, SchoolService service, CancellationToken ct) =>
        {
            var (school, created) = await service.PutAsync(schoolId, problem, ct);
            return created ? Results.Created($"/schools/{school.Id}", school) : Results.Ok(school);
        }).RequireAuthorization(Policies.Timetabler).WithSummary("Create or replace a school's timetabling data (validated first)");

        schools.MapGet("/", async (string schoolId, SchoolService service, CancellationToken ct) =>
            Results.Ok((await service.GetAsync(schoolId, ct)).Summary)).WithSummary("School summary and data fingerprint");

        schools.MapPost("/solves", async (string schoolId, SolveOrder? request, HttpRequest http, SolveService service, CancellationToken ct) =>
        {
            var key = http.Headers["Idempotency-Key"].FirstOrDefault();
            var (job, created) = await service.EnqueueAsync(schoolId, request ?? new SolveOrder(), key, ct);
            return created ? Results.Accepted($"/solves/{job.Id}", job) : Results.Ok(job);
        }).RequireAuthorization(Policies.Timetabler).WithSummary("Queue a solve (202). Repeating an Idempotency-Key returns the original job.");

        schools.MapGet("/timetables", async (string schoolId, TimetableService service, CancellationToken ct) =>
            Results.Ok(await service.ListAsync(schoolId, ct))).WithSummary("All versions, newest first");

        schools.MapGet("/timetables/{version:int}", async (string schoolId, int version, TimetableService service, CancellationToken ct) =>
        {
            var (meta, timetable) = await service.GetAsync(schoolId, version, ct);
            return Results.Ok(new TimetableResponse(meta, timetable.Placements));
        });

        schools.MapGet("/timetables/{version:int}/check", async (string schoolId, int version, TimetableService service, CancellationToken ct) =>
            Results.Ok(await service.CheckAsync(schoolId, version, ct))).WithSummary("Independent hard-constraint check and cost breakdown");

        schools.MapPost("/timetables/{version:int}/publish", async (string schoolId, int version, TimetableService service, CancellationToken ct) =>
            Results.Ok(await service.PublishAsync(schoolId, version, ct))).RequireAuthorization(Policies.Timetabler);

        schools.MapGet("/timetables/{version:int}/groups/{groupId}", async (string schoolId, int version, string groupId, TimetableService service, CancellationToken ct) =>
            Results.Ok(await service.ForGroupAsync(schoolId, version, groupId, ct)));

        schools.MapGet("/timetables/{version:int}/teachers/{teacherId}", async (string schoolId, int version, string teacherId, TimetableService service, CancellationToken ct) =>
            Results.Ok(await service.ForTeacherAsync(schoolId, version, teacherId, ct)));

        schools.MapGet("/timetables/{version:int}/diff", async (string schoolId, int version, int from, TimetableService service, SchoolService schoolService, CancellationToken ct) =>
        {
            var (_, problem) = await schoolService.GetAsync(schoolId, ct);
            var moved = await service.DiffAsync(schoolId, from, version, ct);
            return Results.Ok(moved.Select(m => new MovedActivity(m.ActivityId, Label(problem.Week, m.From), Label(problem.Week, m.To))));
        }).WithSummary("Activities that moved since another version");

        schools.MapPut("/cover/{date}", async (string schoolId, string date, CoverRequest request, CoverService service, CancellationToken ct) =>
        {
            var day = ParseDate(date);
            var (version, plan) = await service.PlanAsync(schoolId, day, request.Absent ?? [], ct);
            return Results.Ok(new CoverResponse(date, version, plan.Cost, plan.SupplyNeeded, plan.Assignments));
        }).RequireAuthorization(Policies.Timetabler).WithSummary("Plan (or re-plan) cover for a date against the published timetable");

        schools.MapGet("/cover/{date}", async (string schoolId, string date, CoverService service, CancellationToken ct) =>
            Results.Ok(await service.GetAsync(schoolId, ParseDate(date), ct)));

        var solves = app.MapGroup("/solves/{jobId}").RequireAuthorization(Policies.Read);
        solves.MapGet("/", async (string jobId, SolveService service, CancellationToken ct) => Results.Ok(await service.GetAsync(jobId, ct)));
        solves.MapDelete("/", async (string jobId, SolveService service, CancellationToken ct) => Results.Ok(await service.CancelAsync(jobId, ct)))
            .RequireAuthorization(Policies.Timetabler);
        return app;
    }

    private static string Label(Week week, int period) => period < 0 ? "unplaced" : week.Label(period);

    private static DateOnly ParseDate(string value) =>
        DateOnly.TryParseExact(value, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var date)
            ? date
            : throw new ValidationException("Invalid date.", ["date must be yyyy-MM-dd"]);
}
