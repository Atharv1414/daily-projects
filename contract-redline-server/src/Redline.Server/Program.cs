using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication.JwtBearer;
using Microsoft.AspNetCore.SignalR;
using Redline.Server;
using Redline.Server.Endpoints;
using Redline.Server.Matters;
using Redline.Server.Persistence;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddOptions<RedlineOptions>().BindConfiguration("Redline").ValidateDataAnnotations().ValidateOnStart();
builder.Services.AddSingleton(TimeProvider.System);
builder.Services.AddSingleton<Tokens>();
builder.Services.AddSingleton<Database>();
builder.Services.AddSingleton<MatterStore>();
builder.Services.AddSingleton<MatterService>();
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddOpenApi();

builder.Services.ConfigureHttpJsonOptions(o =>
{
    o.SerializerOptions.Converters.Add(new JsonStringEnumConverter());
    o.SerializerOptions.AllowOutOfOrderMetadataProperties = true;
});
builder.Services.AddSignalR(o =>
    {
        o.AddFilter(new HubErrors());
        o.MaximumReceiveMessageSize = 1024 * 1024;
    })
    .AddJsonProtocol(o =>
    {
        o.PayloadSerializerOptions.Converters.Add(new JsonStringEnumConverter());
        o.PayloadSerializerOptions.AllowOutOfOrderMetadataProperties = true;
    });

builder.Services.AddAuthentication(JwtBearerDefaults.AuthenticationScheme).AddJwtBearer();
builder.Services.AddOptions<JwtBearerOptions>(JwtBearerDefaults.AuthenticationScheme).Configure<Tokens>((bearer, tokens) =>
{
    bearer.MapInboundClaims = false;
    bearer.TokenValidationParameters = tokens.Validation;
    bearer.Events = new JwtBearerEvents
    {
        // Browsers cannot set headers on a WebSocket, so SignalR sends the token in the query.
        OnMessageReceived = context =>
        {
            if (context.HttpContext.Request.Path.StartsWithSegments("/hubs", StringComparison.Ordinal))
            {
                context.Token ??= context.Request.Query["access_token"];
            }

            return Task.CompletedTask;
        },
    };
});
builder.Services.AddAuthorization();

var app = builder.Build();

// Stop now, not at the first sign-in, if the signing key is missing or weak.
_ = app.Services.GetRequiredService<Tokens>();
await app.Services.GetRequiredService<Database>().MigrateAsync(app.Lifetime.ApplicationStopping);

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapRedline();

await app.RunAsync();

/// <summary>Public so the integration tests can start the server.</summary>
public partial class Program;
