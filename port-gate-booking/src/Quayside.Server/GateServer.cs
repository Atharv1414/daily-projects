using System.Text.Json;
using System.Text.Json.Serialization;

namespace Quayside.Server;

public static class GateServer
{
    /// <summary>Builds one server. The command line and the tests start several of these in one process.</summary>
    public static WebApplication Build(WebApplicationBuilder builder, ServerSettings settings)
    {
        ArgumentNullException.ThrowIfNull(builder);
        ArgumentNullException.ThrowIfNull(settings);
        builder.Services.AddSingleton(settings.Checked());
        builder.Services.AddSingleton(TimeProvider.System);
        builder.Services.AddSingleton<PeerLinks>();
        builder.Services.AddSingleton<ReplicaHost>();
        builder.Services.AddHostedService(s => s.GetRequiredService<PeerLinks>());
        builder.Services.AddHostedService(s => s.GetRequiredService<ReplicaHost>());
        builder.Services.AddHostedService<Housekeeping>();
        builder.Services.AddProblemDetails();
        builder.Services.AddOpenApi();
        builder.Services.ConfigureHttpJsonOptions(o =>
            o.SerializerOptions.Converters.Add(new JsonStringEnumConverter(JsonNamingPolicy.CamelCase)));

        WebApplication app = builder.Build();
        app.UseExceptionHandler();
        app.UseStatusCodePages();
        app.MapOpenApi();
        app.MapGate();
        return app;
    }
}
