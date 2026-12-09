using Microsoft.Extensions.DependencyInjection;
using Mrp.Application.Persistence;
using Mrp.Application.Services;
using Mrp.Domain;

namespace Mrp.Application;

public static class DependencyInjection
{
    /// <summary>Registers persistence, the planning engine (with the factory calendar) and the services.</summary>
    public static IServiceCollection AddMrp(this IServiceCollection services)
    {
        services.AddSingleton(TimeProvider.System);
        services.AddSingleton<Database>();
        services.AddSingleton<MrpStore>();
        services.AddSingleton(DemoData.Calendar());
        services.AddSingleton<MrpEngine>();
        services.AddSingleton<RoughCutCapacity>();
        services.AddSingleton<PlanningService>();
        services.AddSingleton<DemandService>();
        return services;
    }
}
