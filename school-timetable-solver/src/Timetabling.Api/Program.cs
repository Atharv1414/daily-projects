using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication;
using Timetabling.Api;
using Timetabling.Api.Auth;
using Timetabling.Api.Endpoints;
using Timetabling.Application;
using Timetabling.Application.Persistence;
using Timetabling.Application.Services;
using Timetabling.Domain;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<TimetablingOptions>().BindConfiguration(TimetablingOptions.Section).ValidateDataAnnotations().ValidateOnStart();
builder.Services.AddTimetabling();
builder.Services.AddSingleton<SolveWorker>();
builder.Services.AddHostedService(sp => sp.GetRequiredService<SolveWorker>());
builder.Services.AddOptions<ApiKeyOptions>().BindConfiguration(ApiKeyOptions.Section);
builder.Services.AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Policies.Timetabler, p => p.RequireRole("timetabler"))
    .AddPolicy(Policies.Read, p => p.RequireRole("timetabler", "staff"));
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddHealthChecks();
builder.Services.AddOpenApi();

var app = builder.Build();

await app.Services.GetRequiredService<Database>().MigrateAsync();
if (app.Configuration.GetValue("Timetabling:SeedDemoSchool", true))
{
    await app.Services.GetRequiredService<SchoolService>().PutAsync("hollinsford", SchoolGenerator.Generate(), CancellationToken.None);
}

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapHealthChecks("/health");
app.MapTimetabling();

await app.RunAsync();

/// <summary>Visible to the integration tests.</summary>
public partial class Program;
