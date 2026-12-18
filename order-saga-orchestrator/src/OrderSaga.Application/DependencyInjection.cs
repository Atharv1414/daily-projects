using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.DependencyInjection.Extensions;
using OrderSaga.Application.Engine;
using OrderSaga.Application.Participants;
using OrderSaga.Application.Persistence;
using OrderSaga.Application.Services;
using OrderSaga.Domain;

namespace OrderSaga.Application;

public static class DependencyInjection
{
    /// <summary>
    /// Registers the orchestrator and the simulated participants. The host binds <see cref="OrderSagaOptions"/> and may
    /// replace <see cref="TimeProvider"/>, <see cref="FaultInjector"/> or <see cref="SagaDefinition"/> before calling this.
    /// </summary>
    public static IServiceCollection AddOrderSaga(this IServiceCollection services)
    {
        services.TryAddSingleton(TimeProvider.System);
        services.TryAddSingleton(_ => new FaultInjector());
        services.TryAddSingleton(_ => SagaDefinition.Fulfilment());
        services.AddSingleton<SagaMachine>();
        services.AddSingleton<Database>();
        services.AddSingleton<SagaStore>();
        services.AddSingleton<InventoryService>();
        services.AddSingleton<PaymentService>();
        services.AddSingleton<CourierService>();
        services.AddSingleton<NotificationService>();
        services.AddSingleton<StepExecutor>();
        services.AddSingleton<EngineMetrics>();
        services.AddSingleton<SagaEngine>();
        services.AddSingleton<OrderService>();
        services.AddHostedService<SagaWorker>();
        return services;
    }
}
