using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Options;
using Screening.Api;
using Screening.Api.Auth;
using Screening.Api.Endpoints;
using Screening.Application;
using Screening.Application.Persistence;
using Screening.Application.Seeding;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddScreening(builder.Configuration.GetConnectionString("Screening") ?? "Data Source=screening.db");
builder.Services.AddOptions<AuthOptions>().BindConfiguration(AuthOptions.Section);
builder.Services.AddAuthentication(StaffKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, StaffKeyHandler>(StaffKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Policies.Submit, p => p.RequireRole("channel"))
    .AddPolicy(Policies.Investigate, p => p.RequireRole("analyst", "senior"))
    .AddPolicy(Policies.Approve, p => p.RequireRole("senior"))
    .AddPolicy(Policies.Read, p => p.RequireRole("analyst", "senior", "auditor"));
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddHealthChecks().AddDbContextCheck<ScreeningDbContext>();
builder.Services.AddOpenApi();

var app = builder.Build();

await using (var scope = app.Services.CreateAsyncScope())
{
    var db = scope.ServiceProvider.GetRequiredService<ScreeningDbContext>();
    await db.Database.MigrateAsync();
    var seed = scope.ServiceProvider.GetRequiredService<IOptions<SeedOptions>>().Value;
    await DatabaseSeeder.SeedAsync(db, seed, TimeProvider.System.GetUtcNow(), CancellationToken.None);
}

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapHealthChecks("/health");
app.MapPayments();
app.MapCases();
app.MapClaimsAndReports();

await app.RunAsync();

/// <summary>Visible to the integration tests.</summary>
public partial class Program;
