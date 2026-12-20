using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Diagnostics;
using StvCount.Api;
using StvCount.Application;
using StvCount.Application.Persistence;

var builder = WebApplication.CreateBuilder(args);

builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddOpenApi();
builder.Services.AddProblemDetails();
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton(sp =>
    new Database(sp.GetRequiredService<IConfiguration>()["Database:Path"] ?? "stvcount.db"));
builder.Services.AddSingleton<ContestService>();
builder.Services.AddSingleton<BatchIntake>();
builder.Services.AddSingleton<Adjudication>();
builder.Services.AddSingleton<Counting>();
builder.Services.AddSingleton<AuditLog>();

builder.Services
    .AddAuthentication(OfficialsHandler.Scheme_)
    .AddScheme<OfficialsOptions, OfficialsHandler>(OfficialsHandler.Scheme_, null);
builder.Services.AddOptions<OfficialsOptions>(OfficialsHandler.Scheme_).BindConfiguration("Access");
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Roles.Scanner, p => p.RequireRole(Roles.Scanner))
    .AddPolicy(Roles.ReturningOfficer, p => p.RequireRole(Roles.ReturningOfficer))
    .AddPolicy("rules-on-papers", p => p.RequireRole(Roles.Adjudicator, Roles.ReturningOfficer));

var app = builder.Build();
app.Services.GetRequiredService<Database>().Migrate();

app.UseExceptionHandler(errors => errors.Run(async context =>
{
    var error = context.Features.Get<IExceptionHandlerFeature>()?.Error;
    var (status, detail) = error switch
    {
        CountingException { Kind: ErrorKind.Invalid } e => (StatusCodes.Status422UnprocessableEntity, e.Message),
        CountingException { Kind: ErrorKind.NotFound } e => (StatusCodes.Status404NotFound, e.Message),
        CountingException { Kind: ErrorKind.Conflict } e => (StatusCodes.Status409Conflict, e.Message),
        BadHttpRequestException e => (e.StatusCode, "The request body could not be read."),
        _ => (StatusCodes.Status500InternalServerError, "Something went wrong. The operation was rolled back."),
    };
    await Results.Problem(detail, statusCode: status).ExecuteAsync(context);
}));
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi().AllowAnonymous();
app.MapCounting();
app.Run();

/// <summary>Made public so that the integration tests can host the app.</summary>
public partial class Program;
