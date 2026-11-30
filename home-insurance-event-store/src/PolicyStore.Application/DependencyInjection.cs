using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using PolicyStore.Application.Policies;
using PolicyStore.Application.Projections;
using PolicyStore.Application.Queries;
using PolicyStore.Application.Serialization;
using PolicyStore.EventStore;

namespace PolicyStore.Application;

public static class DependencyInjection
{
    public static IServiceCollection AddPolicyStore(this IServiceCollection services, IConfiguration configuration, string connectionString)
    {
        services.AddOptions<PolicyStoreOptions>().Bind(configuration.GetSection(PolicyStoreOptions.Section))
            .Validate(o => o.SnapshotEvery >= 0 && o.MaxConcurrencyRetries >= 1 && o.ProjectionBatchSize > 0, "Invalid PolicyStore options.")
            .ValidateOnStart();
        services.AddSingleton(TimeProvider.System);
        services.AddSingleton(new SqliteDatabase(connectionString));
        services.AddSingleton<SchemaMigrator>();
        services.AddSingleton<SqliteEventStore>();
        services.AddSingleton(_ => EventSerializer.Default);
        services.AddSingleton<PolicyService>();
        services.AddSingleton<PolicyQueries>();
        services.AddSingleton<IProjection, PolicySummaryProjection>();
        services.AddSingleton<IProjection, PremiumLedgerProjection>();
        services.AddSingleton<IProjection, ClaimsRegisterProjection>();
        services.AddSingleton<ProjectionEngine>();
        services.AddHostedService<ProjectionWorker>();
        return services;
    }
}
