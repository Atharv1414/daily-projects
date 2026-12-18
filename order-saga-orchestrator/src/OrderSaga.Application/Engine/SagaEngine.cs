using System.Diagnostics;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using OrderSaga.Application.Participants;
using OrderSaga.Application.Persistence;
using OrderSaga.Domain;

namespace OrderSaga.Application.Engine;

/// <summary>
/// One claim-execute-save round. Any number of engines (threads or processes) can run this against the same database:
/// the lease decides who owns a saga, and participant idempotency makes a repeated step harmless.
/// </summary>
public sealed partial class SagaEngine(
    SagaStore store,
    SagaMachine machine,
    StepExecutor executor,
    EngineMetrics metrics,
    TimeProvider time,
    IOptions<OrderSagaOptions> options,
    ILogger<SagaEngine> logger)
{
    private readonly OrderSagaOptions _options = options.Value;

    /// <summary>
    /// Test hook: called after a step has run and before its result is saved. Returning true simulates the process
    /// dying at the worst possible moment, after the participant committed and before the orchestrator recorded it.
    /// </summary>
    public Func<SagaRecord, StepOutcome, bool>? CrashAfterStep { get; set; }

    public SagaMachine Machine => machine;

    /// <summary>Claims due sagas for <paramref name="worker"/> and advances each by one action. Returns how many it advanced.</summary>
    public async Task<int> RunOnceAsync(string worker, CancellationToken ct = default)
    {
        var lease = TimeSpan.FromSeconds(_options.LeaseSeconds);
        var claimed = await store.ClaimDueAsync(worker, time.GetUtcNow(), lease, _options.ClaimBatchSize, ct);
        var advanced = 0;
        foreach (var record in claimed)
        {
            if (ct.IsCancellationRequested)
            {
                await store.ReleaseAsync(worker, record.State.Id, CancellationToken.None);
                continue;
            }

            if (await AdvanceAsync(worker, record, ct))
            {
                advanced++;
            }
        }

        return advanced;
    }

    /// <summary>Runs engines until no saga is due (or the step limit is hit). Used by the simulator and tests.</summary>
    public async Task<int> DrainAsync(string worker, int maxRounds = 10_000, CancellationToken ct = default)
    {
        var total = 0;
        for (var round = 0; round < maxRounds; round++)
        {
            var n = await RunOnceAsync(worker, ct);
            if (n == 0)
            {
                return total;
            }

            total += n;
        }

        return total;
    }

    private async Task<bool> AdvanceAsync(string worker, SagaRecord record, CancellationToken ct)
    {
        var state = record.State;
        var cancel = machine.ApplyCancellation(state, time.GetUtcNow());
        if (cancel is not null)
        {
            metrics.Cancellation();
            return await SaveAsync(worker, record, cancel, null, ct);
        }

        var action = machine.NextAction(state);
        if (action is null)
        {
            await store.ReleaseAsync(worker, state.Id, ct);
            return false;
        }

        var (stepName, compensation) = action.Value;
        var step = machine.Definition[state.StepIndex];
        var request = new StepRequest(state.Id, StepExecutor.KeyFor(state.Id, stepName), state.Attempt + 1, record.Order, state.Data);
        var watch = Stopwatch.StartNew();
        var outcome = await executor.RunAsync(step, compensation, request, ct);
        watch.Stop();
        metrics.Step(stepName, compensation, outcome.Kind, watch.Elapsed.TotalMilliseconds);

        if (CrashAfterStep?.Invoke(record, outcome) == true)
        {
            metrics.SimulatedCrash();
            LogCrash(logger, state.Id, stepName);
            return false;
        }

        var transition = machine.Apply(state, outcome, time.GetUtcNow());
        if (transition.State.Status != state.Status)
        {
            LogStatus(logger, state.Id, state.Status, transition.State.Status, transition.Event.Detail);
            metrics.Finished(transition.State.Status);
        }

        return await SaveAsync(worker, record, transition, watch.Elapsed.TotalMilliseconds, ct);
    }

    private async Task<bool> SaveAsync(string worker, SagaRecord record, Transition transition, double? ms, CancellationToken ct)
    {
        if (await store.SaveAsync(worker, transition, ms, ct))
        {
            return true;
        }

        // Someone else holds the lease now (ours expired mid-step). Their retry will hit the same idempotency key.
        metrics.LeaseLost();
        LogLeaseLost(logger, record.State.Id, worker);
        return false;
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Saga {SagaId}: {From} -> {To} ({Detail})")]
    private static partial void LogStatus(ILogger logger, Guid sagaId, SagaStatus from, SagaStatus to, string? detail);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Saga {SagaId}: lease lost by {Worker}; result discarded")]
    private static partial void LogLeaseLost(ILogger logger, Guid sagaId, string worker);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Saga {SagaId}: simulated crash after {Step}")]
    private static partial void LogCrash(ILogger logger, Guid sagaId, StepName step);
}
