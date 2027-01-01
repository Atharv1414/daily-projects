using System.Security.Claims;
using System.Text.Json.Serialization;
using Kidney.Api;
using Kidney.Application;
using Kidney.Domain;
using Kidney.Optimiser;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Diagnostics;

var builder = WebApplication.CreateBuilder(args);
builder.Services.AddOpenApi();
builder.Services.AddProblemDetails();
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton(s => new Database(s.GetRequiredService<IConfiguration>().GetConnectionString("Scheme")!));
builder.Services.AddSingleton<SchemeService>();
builder.Services.AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);
builder.Services.AddAuthorization();
builder.Services.ConfigureHttpJsonOptions(o =>
{
    o.SerializerOptions.Converters.Add(new JsonStringEnumConverter());
    o.SerializerOptions.MaxDepth = 4096;
});

var app = builder.Build();
app.Services.GetRequiredService<Database>().Migrate();
app.UseExceptionHandler(errors => errors.Run(Problems.Write));
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();

var api = app.MapGroup(string.Empty).RequireAuthorization();

api.MapPost("/entries", (NewParticipant body, SchemeService scheme, ClaimsPrincipal user) =>
{
    var created = scheme.Register(body, ApiKeyHandler.ActorOf(user));
    return Results.Created($"/entries/{Uri.EscapeDataString(created.Id)}", created);
});
api.MapGet("/entries/{id}", (string id, SchemeService scheme, ClaimsPrincipal user) => scheme.Get(id, ApiKeyHandler.ActorOf(user)));
api.MapPost("/entries/{id}/pause", (string id, SchemeService scheme, ClaimsPrincipal user) => scheme.SetPaused(id, true, ApiKeyHandler.ActorOf(user)));
api.MapPost("/entries/{id}/resume", (string id, SchemeService scheme, ClaimsPrincipal user) => scheme.SetPaused(id, false, ApiKeyHandler.ActorOf(user)));

api.MapPost("/runs", (SchemeService scheme, ClaimsPrincipal user, CancellationToken cancel) =>
{
    var run = scheme.StartRun(ApiKeyHandler.ActorOf(user), cancel);
    return Results.Created($"/runs/{run.Id}", run);
});
api.MapGet("/runs/{id:long}", (long id, SchemeService scheme, ClaimsPrincipal user) => scheme.GetRun(id, ApiKeyHandler.ActorOf(user)));
api.MapGet("/runs/{id:long}/certificate", (long id, SchemeService scheme, ClaimsPrincipal user) => scheme.GetCertificate(id, ApiKeyHandler.ActorOf(user)));
api.MapPost("/runs/{id:long}/verify", (long id, SchemeService scheme, ClaimsPrincipal user) => scheme.Verify(id, ApiKeyHandler.ActorOf(user)));
api.MapPost("/runs/{id:long}/close", (long id, SchemeService scheme, ClaimsPrincipal user) => scheme.CloseRun(id, ApiKeyHandler.ActorOf(user)));

api.MapPost("/exchanges/{id:long}/failures", (long id, int version, FailureReport body, SchemeService scheme, ClaimsPrincipal user) =>
    scheme.ReportFailure(id, body, version, ApiKeyHandler.ActorOf(user)));
api.MapPost("/exchanges/{id:long}/complete", (long id, int version, SchemeService scheme, ClaimsPrincipal user) =>
    scheme.Complete(id, version, ApiKeyHandler.ActorOf(user)));
api.MapGet("/audit", (SchemeService scheme, ClaimsPrincipal user, long after = 0, int limit = 50) =>
    scheme.Audit(ApiKeyHandler.ActorOf(user), after, limit));

app.Run();

internal static class Problems
{
    /// <summary>Turns a known mistake into a clear 4xx answer, and anything else into a 500 with no details.</summary>
    public static Task Write(HttpContext context)
    {
        var error = context.Features.Get<IExceptionHandlerFeature>()?.Error;
        var (status, code, message) = error switch
        {
            KidneyException e => (StatusOf(e.Code), e.Code, e.Message),
            SolverException => (503, "no-proof", "No plan could be proved best in the time allowed. Nothing was saved."),
            BadHttpRequestException e => (e.StatusCode, "bad-request", "The request could not be read."),
            _ => (500, "error", "Something went wrong."),
        };
        return Results.Problem(message, statusCode: status, title: code).ExecuteAsync(context);
    }

    private static int StatusOf(string code) => code switch
    {
        "not-found" => 404,
        "forbidden" => 403,
        "duplicate-id" or "run-open" or "wrong-state" or "stale" or "unsettled" => 409,
        _ => 400,
    };
}

public partial class Program;
