using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Screening.Application.Cases;
using Screening.Application.Claims;
using Screening.Application.Payments;
using Screening.Application.Persistence;
using Screening.Application.Pipeline;
using Screening.Application.Reports;
using Screening.Application.Seeding;

namespace Screening.Application;

public static class DependencyInjection
{
    public static IServiceCollection AddScreening(this IServiceCollection services, string connectionString)
    {
        services.AddDbContext<ScreeningDbContext>(o => o.UseSqlite(connectionString).AddInterceptors(new SqlitePragmas()));
        services.AddOptions<ScreeningOptions>().BindConfiguration(ScreeningOptions.Section)
            .Validate(o => o.QueueCapacity > 0 && o.MaxBatch > 0, "Queue capacity and batch size must be positive.")
            .Validate(o => o.VulnerableHoldAt <= o.HoldAt && o.HoldAt < o.BlockAt, "Need VulnerableHoldAt <= HoldAt < BlockAt.")
            .ValidateOnStart();
        services.AddOptions<SeedOptions>().BindConfiguration(SeedOptions.Section);
        services.AddSingleton(TimeProvider.System);
        services.AddSingleton<ProfileStore>();
        services.AddSingleton<ScreeningInbox>();
        services.AddHostedService<ScreeningWorker>();
        services.AddScoped<PaymentService>();
        services.AddScoped<CaseService>();
        services.AddScoped<ClaimService>();
        services.AddScoped<ReportService>();
        return services;
    }
}
