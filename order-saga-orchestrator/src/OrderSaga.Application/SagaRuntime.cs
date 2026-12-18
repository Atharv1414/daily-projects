using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Logging.Abstractions;
using OrderSaga.Application.Engine;
using OrderSaga.Application.Participants;
using OrderSaga.Application.Persistence;
using OrderSaga.Application.Services;
using OrderSaga.Domain;
using MsOptions = Microsoft.Extensions.Options.Options;

namespace OrderSaga.Application;

/// <summary>
/// The whole orchestrator wired by hand, without a host: for the simulator, the benchmark and tests. Several engines
/// can share one database file, standing in for several orchestrator processes.
/// </summary>
public sealed class SagaRuntime : IDisposable
{
    private SagaRuntime(OrderSagaOptions options, FaultInjector faults, TimeProvider time, SagaDefinition definition, ILoggerFactory loggers)
    {
        var opts = MsOptions.Create(options);
        Options = options;
        Faults = faults;
        Time = time;
        Database = new Database(opts, loggers.CreateLogger<Database>());
        Store = new SagaStore(Database);
        Machine = new SagaMachine(definition);
        Metrics = new EngineMetrics();
        Executor = new StepExecutor(
            new InventoryService(Database, faults),
            new PaymentService(Database, faults),
            new CourierService(Database, faults),
            new NotificationService(Database, faults));
        Engine = new SagaEngine(Store, Machine, Executor, Metrics, time, opts, loggers.CreateLogger<SagaEngine>());
        Orders = new OrderService(Store, Machine, time);
    }

    public OrderSagaOptions Options { get; }

    public FaultInjector Faults { get; }

    public TimeProvider Time { get; }

    public Database Database { get; }

    public SagaStore Store { get; }

    public SagaMachine Machine { get; }

    public EngineMetrics Metrics { get; }

    public StepExecutor Executor { get; }

    public SagaEngine Engine { get; }

    public OrderService Orders { get; }

    public static async Task<SagaRuntime> CreateAsync(
        OrderSagaOptions options,
        FaultInjector? faults = null,
        TimeProvider? time = null,
        SagaDefinition? definition = null,
        ILoggerFactory? loggers = null,
        CancellationToken ct = default)
    {
        var runtime = new SagaRuntime(options, faults ?? new FaultInjector(), time ?? TimeProvider.System, definition ?? SagaDefinition.Fulfilment(), loggers ?? NullLoggerFactory.Instance);
        await runtime.Database.MigrateAsync(ct);
        await Catalogue.SeedAsync(runtime.Database, ct);
        return runtime;
    }

    /// <summary>A second engine over the same database, as if it were another process.</summary>
    public SagaEngine NewEngine() =>
        new(Store, Machine, Executor, Metrics, Time, MsOptions.Create(Options), NullLogger<SagaEngine>.Instance);

    public void Dispose() => Metrics.Dispose();
}

/// <summary>A clock that only moves when told to: lets a chaos run cover minutes of backoff in milliseconds.</summary>
public sealed class ManualClock(DateTimeOffset start) : TimeProvider
{
    private long _ticks = start.UtcTicks;

    public override DateTimeOffset GetUtcNow() => new(Interlocked.Read(ref _ticks), TimeSpan.Zero);

    public void Advance(TimeSpan by) => Interlocked.Add(ref _ticks, by.Ticks);
}
