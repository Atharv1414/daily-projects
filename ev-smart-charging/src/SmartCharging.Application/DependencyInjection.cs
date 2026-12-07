using Microsoft.Extensions.DependencyInjection;
using SmartCharging.Application.Persistence;
using SmartCharging.Application.Services;

namespace SmartCharging.Application;

public static class DependencyInjection
{
    /// <summary>Registers the charging services. Options are bound by the host (see <see cref="ChargingOptions"/>).</summary>
    public static IServiceCollection AddSmartCharging(this IServiceCollection services)
    {
        services.AddSingleton(TimeProvider.System);
        services.AddSingleton<Database>();
        services.AddSingleton<ChargingStore>();
        services.AddSingleton<ReplanRequests>();
        services.AddSingleton<SessionService>();
        services.AddSingleton<PlanningService>();
        return services;
    }
}
