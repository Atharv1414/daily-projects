using Microsoft.Extensions.DependencyInjection;
using MobileRating.Application.Persistence;
using MobileRating.Application.Pipeline;
using MobileRating.Application.Services;

namespace MobileRating.Application;

public static class DependencyInjection
{
    /// <summary>Registers the rating services. Options are bound by the host (see <see cref="RatingOptions"/>).</summary>
    public static IServiceCollection AddMobileRating(this IServiceCollection services)
    {
        services.AddSingleton(TimeProvider.System);
        services.AddSingleton<Database>();
        services.AddSingleton<RatingService>();
        services.AddSingleton<AccountService>();
        services.AddSingleton<BillingService>();
        services.AddSingleton<IngestionPipeline>();
        return services;
    }
}
