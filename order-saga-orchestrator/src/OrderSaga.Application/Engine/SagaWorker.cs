using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace OrderSaga.Application.Engine;

/// <summary>
/// The hosted orchestrator: <see cref="OrderSagaOptions.WorkerCount"/> independent claim loops. Each idles for the
/// poll interval when nothing is due. On shutdown, in-flight steps finish or time out; unsaved work is recovered by
/// lease expiry, which is the same path as a crash, so there is only one recovery mechanism to trust.
/// </summary>
public sealed partial class SagaWorker(SagaEngine engine, TimeProvider time, IOptions<OrderSagaOptions> options, ILogger<SagaWorker> logger) : BackgroundService
{
    private readonly OrderSagaOptions _options = options.Value;

    protected override Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var loops = Enumerable.Range(0, _options.WorkerCount)
            .Select(i => LoopAsync($"{Environment.MachineName}/{Environment.ProcessId}/w{i}", stoppingToken));
        return Task.WhenAll(loops);
    }

    private async Task LoopAsync(string worker, CancellationToken ct)
    {
        LogStarted(logger, worker);
        while (!ct.IsCancellationRequested)
        {
            try
            {
                if (await engine.RunOnceAsync(worker, ct) == 0)
                {
                    await Task.Delay(TimeSpan.FromMilliseconds(_options.PollIntervalMs), time, ct);
                }
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested)
            {
                break;
            }
            catch (Exception e) when (e is not OperationCanceledException)
            {
                // A database hiccup must not kill the loop; the leases make the retry safe.
                LogLoopError(logger, e, worker);
                await Task.Delay(TimeSpan.FromSeconds(1), time, ct).ContinueWith(_ => { }, TaskScheduler.Default);
            }
        }
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Saga worker {Worker} started")]
    private static partial void LogStarted(ILogger logger, string worker);

    [LoggerMessage(Level = LogLevel.Error, Message = "Saga worker {Worker} round failed")]
    private static partial void LogLoopError(ILogger logger, Exception e, string worker);
}
