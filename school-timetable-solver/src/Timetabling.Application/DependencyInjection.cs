using Microsoft.Extensions.DependencyInjection;
using Timetabling.Application.Persistence;
using Timetabling.Application.Services;

namespace Timetabling.Application;

public static class DependencyInjection
{
    /// <summary>Registers the timetabling services. Options are bound by the host (see <see cref="TimetablingOptions"/>).</summary>
    public static IServiceCollection AddTimetabling(this IServiceCollection services)
    {
        services.AddSingleton(TimeProvider.System);
        services.AddSingleton<Database>();
        services.AddSingleton<TimetableStore>();
        services.AddSingleton<SolveRequests>();
        services.AddSingleton<SchoolService>();
        services.AddSingleton<SolveService>();
        services.AddSingleton<TimetableService>();
        services.AddSingleton<CoverService>();
        return services;
    }
}
