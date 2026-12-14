using Microsoft.Extensions.DependencyInjection;
using WardWatch.Application.Persistence;
using WardWatch.Application.Services;

namespace WardWatch.Application;

public static class DependencyInjection
{
    /// <summary>Registers WardWatch services. The host binds <see cref="WardWatchOptions"/> and may replace the <see cref="TimeProvider"/>.</summary>
    public static IServiceCollection AddWardWatch(this IServiceCollection services)
    {
        services.AddSingleton(TimeProvider.System);
        services.AddSingleton<Database>();
        services.AddSingleton<WardStore>();
        services.AddSingleton<EventHub>();
        services.AddSingleton<IngestBuffer>();
        services.AddSingleton<WardService>();
        services.AddSingleton<IngestWorker>();
        services.AddSingleton<SweeperWorker>();
        return services;
    }
}
