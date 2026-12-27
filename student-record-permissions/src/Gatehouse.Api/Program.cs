using Gatehouse.Api;
using Gatehouse.Storage;
using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authorization;
using Microsoft.Extensions.Options;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<GatehouseSettings>()
    .BindConfiguration(GatehouseSettings.Section)
    .ValidateDataAnnotations()
    .ValidateOnStart();
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton(services =>
    new RelationshipStore(new Database(services.GetRequiredService<IOptions<GatehouseSettings>>().Value.Database), services.GetRequiredService<TimeProvider>()));
builder.Services.AddSingleton(services =>
{
    var settings = services.GetRequiredService<IOptions<GatehouseSettings>>().Value;
    var options = new PermissionOptions { Staleness = TimeSpan.FromSeconds(settings.StalenessSeconds), CacheCapacity = settings.CacheCapacity };
    return new PermissionService(services.GetRequiredService<RelationshipStore>(), services.GetRequiredService<TimeProvider>(), options);
});
builder.Services.AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);

// Anything not marked otherwise needs a key, so a forgotten attribute fails closed.
builder.Services.AddAuthorizationBuilder()
    .SetFallbackPolicy(new AuthorizationPolicyBuilder().RequireAuthenticatedUser().Build());
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddOpenApi();

// A missing or null field is the caller's mistake (400), not ours (500).
builder.Services.ConfigureHttpJsonOptions(options =>
{
    options.SerializerOptions.RespectNullableAnnotations = true;
    options.SerializerOptions.RespectRequiredConstructorParameters = true;
});

var app = builder.Build();
app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi().AllowAnonymous();
app.MapGatehouse();
app.Run();

public partial class Program;
