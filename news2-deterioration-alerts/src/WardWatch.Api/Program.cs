using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication;
using WardWatch.Api;
using WardWatch.Api.Auth;
using WardWatch.Api.Endpoints;
using WardWatch.Application;
using WardWatch.Application.Persistence;
using WardWatch.Application.Services;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<WardWatchOptions>().BindConfiguration(WardWatchOptions.Section).ValidateDataAnnotations().ValidateOnStart();
builder.Services.AddWardWatch();
builder.Services.AddHostedService(sp => sp.GetRequiredService<IngestWorker>());
builder.Services.AddHostedService(sp => sp.GetRequiredService<SweeperWorker>());
builder.Services.AddOptions<ApiKeyOptions>().BindConfiguration(ApiKeyOptions.Section);
builder.Services.AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Policies.Device, p => p.RequireRole("device"))
    .AddPolicy(Policies.Clinician, p => p.RequireRole(Policies.ClinicalRoles))
    .AddPolicy(Policies.Read, p => p.RequireRole([.. Policies.ClinicalRoles, "viewer"]));
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddHealthChecks();
builder.Services.AddOpenApi();

var app = builder.Build();

await app.Services.GetRequiredService<Database>().MigrateAsync();
var ward = app.Services.GetRequiredService<WardService>();
await ward.LoadAsync();
if (app.Configuration.GetValue("WardWatch:SeedDemoWard", true) && (await ward.WardsAsync()).Count == 0)
{
    await DemoWard.SeedAsync(ward, app.Services.GetRequiredService<TimeProvider>());
}

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapHealthChecks("/health");
app.MapWardWatch();

await app.RunAsync();

/// <summary>Visible to the integration tests.</summary>
public partial class Program;
