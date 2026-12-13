using System.Text.Json.Serialization;
using AdDecisioning.Api;
using AdDecisioning.Api.Auth;
using AdDecisioning.Api.Endpoints;
using AdDecisioning.Application;
using AdDecisioning.Application.Persistence;
using AdDecisioning.Application.Services;
using AdDecisioning.Domain;
using Microsoft.AspNetCore.Authentication;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<AdServerOptions>().BindConfiguration(AdServerOptions.Section).ValidateDataAnnotations().ValidateOnStart();
builder.Services.AddAdServer();
builder.Services.AddHostedService(sp => sp.GetRequiredService<WriterWorker>());
builder.Services.AddHostedService(sp => sp.GetRequiredService<SweeperWorker>());
builder.Services.AddOptions<ApiKeyOptions>().BindConfiguration(ApiKeyOptions.Section);
builder.Services.AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Policies.Player, p => p.RequireRole("player", "trafficker"))
    .AddPolicy(Policies.Traffic, p => p.RequireRole("trafficker"))
    .AddPolicy(Policies.Read, p => p.RequireRole("trafficker", "viewer"));
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddHealthChecks();
builder.Services.AddOpenApi();

var app = builder.Build();

await app.Services.GetRequiredService<Database>().MigrateAsync();
var state = app.Services.GetRequiredService<EngineState>();
if (app.Configuration.GetValue("AdServer:SeedDemoBook", true) && (await app.Services.GetRequiredService<AdStore>().LineItemsAsync()).Count == 0)
{
    var store = app.Services.GetRequiredService<AdStore>();
    foreach (var line in Kestrelview.Book())
    {
        await store.UpsertLineItemAsync(line, null, DateTimeOffset.UtcNow);
    }
}

await state.RehydrateAsync(app.Services.GetRequiredService<TimeProvider>().GetUtcNow());

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapHealthChecks("/health");
app.MapAdServer();

await app.RunAsync();

/// <summary>Visible to the integration tests.</summary>
public partial class Program;
