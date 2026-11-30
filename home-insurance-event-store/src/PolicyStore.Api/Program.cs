using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication;
using PolicyStore.Api;
using PolicyStore.Api.Auth;
using PolicyStore.Api.Endpoints;
using PolicyStore.Application;
using PolicyStore.Application.Seeding;
using PolicyStore.EventStore;

var builder = WebApplication.CreateBuilder(args);

var connectionString = builder.Configuration.GetConnectionString("Policies") ?? "Data Source=policies.db";
builder.Services.AddPolicyStore(builder.Configuration, connectionString);
builder.Services.AddOptions<AuthOptions>().BindConfiguration(AuthOptions.Section);
builder.Services.AddAuthentication(StaffKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, StaffKeyHandler>(StaffKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Policies.Read, p => p.RequireRole("underwriter", "claims", "auditor", "admin"))
    .AddPolicy(Policies.Underwrite, p => p.RequireRole("underwriter"))
    .AddPolicy(Policies.Claims, p => p.RequireRole("claims"))
    .AddPolicy(Policies.Admin, p => p.RequireRole("admin"));
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddHealthChecks();
builder.Services.AddOpenApi();

var app = builder.Build();

await app.Services.GetRequiredService<SchemaMigrator>().MigrateAsync();
var seed = app.Configuration.GetValue("Seed:Policies", 0);
if (seed > 0 && await app.Services.GetRequiredService<SqliteEventStore>().HeadPositionAsync() == 0)
{
    await PortfolioSimulator.RunAsync(app.Services.GetRequiredService<SqliteDatabase>(), seed, 2026, new DateTimeOffset(2025, 1, 6, 9, 0, 0, TimeSpan.Zero));
}

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapHealthChecks("/health");
app.MapPolicies();
app.MapReports();

await app.RunAsync();

/// <summary>Visible to the integration tests.</summary>
public partial class Program;
