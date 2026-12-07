using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication;
using SmartCharging.Api;
using SmartCharging.Api.Auth;
using SmartCharging.Api.Endpoints;
using SmartCharging.Application;
using SmartCharging.Application.Persistence;
using SmartCharging.Application.Services;
using SmartCharging.Domain;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<ChargingOptions>().BindConfiguration(ChargingOptions.Section).ValidateDataAnnotations().ValidateOnStart();
builder.Services.AddSmartCharging();
builder.Services.AddHostedService<ReplanWorker>();
builder.Services.AddOptions<ApiKeyOptions>().BindConfiguration(ApiKeyOptions.Section);
builder.Services.AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Policies.ChargePoint, p => p.RequireRole("chargepoint", "operator"))
    .AddPolicy(Policies.Operate, p => p.RequireRole("operator"))
    .AddPolicy(Policies.Read, p => p.RequireRole("operator", "viewer", "chargepoint"));
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddHealthChecks();
builder.Services.AddOpenApi();

var app = builder.Build();

await app.Services.GetRequiredService<Database>().MigrateAsync();
if (app.Configuration.GetValue("Charging:SeedDemoSite", true))
{
    await app.Services.GetRequiredService<ChargingStore>().SeedSiteAsync(Calderbrook.Site, Calderbrook.Chargers);
}

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapHealthChecks("/health");
app.MapCharging();

await app.RunAsync();

/// <summary>Visible to the integration tests.</summary>
public partial class Program;
