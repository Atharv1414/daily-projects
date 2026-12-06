using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication;
using MobileRating.Api;
using MobileRating.Api.Auth;
using MobileRating.Api.Endpoints;
using MobileRating.Application;
using MobileRating.Application.Persistence;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<RatingOptions>().BindConfiguration(RatingOptions.Section).ValidateDataAnnotations().ValidateOnStart();
builder.Services.AddMobileRating();
builder.Services.AddOptions<ApiKeyOptions>().BindConfiguration(ApiKeyOptions.Section);
builder.Services.AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Policies.Ingest, p => p.RequireRole("mediation"))
    .AddPolicy(Policies.Bill, p => p.RequireRole("billing"))
    .AddPolicy(Policies.Read, p => p.RequireRole("billing", "care"));
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddHealthChecks();
builder.Services.AddOpenApi();

var app = builder.Build();

await app.Services.GetRequiredService<Database>().MigrateAsync();

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapHealthChecks("/health");
app.MapRating();

await app.RunAsync();

/// <summary>Visible to the integration tests.</summary>
public partial class Program;
