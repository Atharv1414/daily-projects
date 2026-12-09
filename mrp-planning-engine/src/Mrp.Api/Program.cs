using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication;
using Mrp.Api;
using Mrp.Api.Auth;
using Mrp.Api.Endpoints;
using Mrp.Application;
using Mrp.Application.Persistence;
using Mrp.Domain;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<MrpOptions>().BindConfiguration(MrpOptions.Section).ValidateDataAnnotations().ValidateOnStart();
builder.Services.AddMrp();
builder.Services.AddOptions<ApiKeyOptions>().BindConfiguration(ApiKeyOptions.Section);
builder.Services.AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Policies.Plan, p => p.RequireRole("planner"))
    .AddPolicy(Policies.Read, p => p.RequireRole("planner", "viewer"));
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddHealthChecks();
builder.Services.AddOpenApi();

var app = builder.Build();

await app.Services.GetRequiredService<Database>().MigrateAsync();
var store = app.Services.GetRequiredService<MrpStore>();
if (app.Configuration.GetValue("Mrp:SeedDemoData", true) && await store.IsEmptyAsync())
{
    var weeks = app.Configuration.GetValue("Mrp:HorizonWeeks", 26);
    await store.SeedAsync(DemoData.Build(weeks: weeks));
}

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapHealthChecks("/health");
app.MapMasterData();
app.MapPlanning();

await app.RunAsync();

/// <summary>Visible to the integration tests.</summary>
public partial class Program;
