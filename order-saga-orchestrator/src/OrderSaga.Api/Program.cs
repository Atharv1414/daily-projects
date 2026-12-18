using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication;
using OrderSaga.Api;
using OrderSaga.Api.Auth;
using OrderSaga.Api.Endpoints;
using OrderSaga.Application;
using OrderSaga.Application.Participants;
using OrderSaga.Application.Persistence;
using OrderSaga.Application.Services;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<OrderSagaOptions>().BindConfiguration(OrderSagaOptions.Section).ValidateDataAnnotations().ValidateOnStart();

// Simulated downstream faults, so the running API shows retries and compensations without any real services.
var faults = builder.Configuration.GetSection("Faults");
builder.Services.AddSingleton(_ =>
{
    var injector = new FaultInjector(faults.GetValue("Seed", 7)) { Enabled = faults.GetValue("Enabled", false) };
    var profile = new FaultProfile(faults.GetValue("UnavailableRate", 0.0), faults.GetValue("LostReplyRate", 0.0));
    foreach (var service in "inventory,payments,courier,notifications".Split(','))
    {
        injector.Set(service, profile);
    }

    return injector;
});
builder.Services.AddOrderSaga();
builder.Services.AddOptions<ApiKeyOptions>().BindConfiguration(ApiKeyOptions.Section);
builder.Services.AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Policies.Shop, p => p.RequireRole(Policies.Shop))
    .AddPolicy(Policies.Ops, p => p.RequireRole(Policies.Ops));
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddHealthChecks();
builder.Services.AddOpenApi();

var app = builder.Build();

var database = app.Services.GetRequiredService<Database>();
await database.MigrateAsync();
if (app.Configuration.GetValue("OrderSaga:SeedCatalogue", true))
{
    await Catalogue.SeedAsync(database);
}

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapHealthChecks("/health");
app.MapOrderSaga();

await app.RunAsync();

/// <summary>Visible to the integration tests.</summary>
public partial class Program;
