using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Diagnostics;
using Safeguarding.Api;
using Safeguarding.Application;
using Safeguarding.Application.Persistence;
using Safeguarding.Application.Services;
using Safeguarding.Domain;
using Safeguarding.Domain.Matching;

var builder = WebApplication.CreateBuilder(args);

builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddOpenApi();
builder.Services.AddProblemDetails();
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton(sp =>
    new Database(sp.GetRequiredService<IConfiguration>()["Database:Path"] ?? "safeguarding.db"));
builder.Services.AddSingleton(sp =>
    new UkCalendar(sp.GetRequiredService<IConfiguration>().GetSection("Calendar:ExtraHolidays").Get<DateOnly[]>()));
builder.Services.AddSingleton(sp =>
    sp.GetRequiredService<IConfiguration>().GetSection("Matching").Get<MatchingOptions>() ?? MatchingOptions.Default);
builder.Services.AddSingleton<ImportService>();
builder.Services.AddSingleton<ReconciliationService>();
builder.Services.AddSingleton<ManualMatchService>();

builder.Services
    .AddAuthentication(ApiKeyHandler.SchemeName)
    .AddScheme<ApiKeyOptions, ApiKeyHandler>(ApiKeyHandler.SchemeName, null);
builder.Services.AddOptions<ApiKeyOptions>(ApiKeyHandler.SchemeName).BindConfiguration("Access");
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Roles.Operator, p => p.RequireRole(Roles.Operator))
    .AddPolicy(Roles.Analyst, p => p.RequireRole(Roles.Analyst));

var app = builder.Build();
app.Services.GetRequiredService<Database>().Migrate();

app.UseExceptionHandler(errors => errors.Run(async context =>
{
    var error = context.Features.Get<IExceptionHandlerFeature>()?.Error;
    var (status, detail) = error switch
    {
        SafeguardingException { Kind: ErrorKind.Invalid } e => (StatusCodes.Status422UnprocessableEntity, e.Message),
        SafeguardingException { Kind: ErrorKind.NotFound } e => (StatusCodes.Status404NotFound, e.Message),
        SafeguardingException { Kind: ErrorKind.Conflict } e => (StatusCodes.Status409Conflict, e.Message),
        BadHttpRequestException e => (e.StatusCode, "The request could not be read."),
        _ => (StatusCodes.Status500InternalServerError, "Something went wrong. Nothing was saved."),
    };
    await Results.Problem(detail, statusCode: status).ExecuteAsync(context);
}));
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi().AllowAnonymous();
app.MapSafeguarding();
app.Run();

/// <summary>Made public so that the integration tests can host the app.</summary>
public partial class Program;
