using AdDecisioning.Application.Persistence;
using AdDecisioning.Application.Services;
using Microsoft.Extensions.DependencyInjection;

namespace AdDecisioning.Application;

public static class DependencyInjection
{
    /// <summary>Registers the ad server's services. Options are bound by the host (see <see cref="AdServerOptions"/>).</summary>
    public static IServiceCollection AddAdServer(this IServiceCollection services)
    {
        services.AddSingleton(TimeProvider.System);
        services.AddSingleton<Database>();
        services.AddSingleton<AdStore>();
        services.AddSingleton<WriteChannel>();
        services.AddSingleton<EngineState>();
        services.AddSingleton<LineItemService>();
        services.AddSingleton<DecisionService>();
        services.AddSingleton<BeaconService>();
        services.AddSingleton<ReportService>();
        services.AddSingleton<WriterWorker>();
        services.AddSingleton<SweeperWorker>();
        return services;
    }
}
