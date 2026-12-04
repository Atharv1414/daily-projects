using System.Diagnostics.Metrics;
using System.Threading.Channels;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using Screening.Application.Persistence;

namespace Screening.Application.Pipeline;

/// <summary>
/// Bounded channel in front of the single screening writer. Producers (API requests) wait when it is full, which
/// pushes back on callers instead of letting memory grow; past the timeout they get a 503 and can retry.
/// </summary>
public sealed class ScreeningInbox
{
    private readonly Channel<WorkItem> _channel;
    private readonly TimeSpan _enqueueTimeout;

    public ScreeningInbox(IOptions<ScreeningOptions> options)
    {
        ArgumentNullException.ThrowIfNull(options);
        _enqueueTimeout = options.Value.EnqueueTimeout;
        _channel = Channel.CreateBounded<WorkItem>(new BoundedChannelOptions(options.Value.QueueCapacity)
        {
            FullMode = BoundedChannelFullMode.Wait,
            SingleReader = true,
            SingleWriter = false,
        });
    }

    public ChannelReader<WorkItem> Reader => _channel.Reader;

    public int Depth => _channel.Reader.Count;

    public async Task<PaymentOutcome> ScreenAsync(PaymentRequest request, DateTimeOffset at, CancellationToken ct)
    {
        var done = new TaskCompletionSource<PaymentOutcome>(TaskCreationOptions.RunContinuationsAsynchronously);
        await PostAsync(new ScreenWork(request, at, done), ct);
        return await done.Task.WaitAsync(ct);
    }

    public async Task PostAsync(WorkItem item, CancellationToken ct)
    {
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(_enqueueTimeout);
        try
        {
            await _channel.Writer.WriteAsync(item, timeout.Token);
        }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested)
        {
            throw new OverloadedException("Screening queue is full; retry shortly.");
        }
    }

    public void Complete() => _channel.Writer.TryComplete();
}

/// <summary>Drains the queue in batches and runs them through <see cref="ScreeningProcessor"/>.</summary>
public sealed partial class ScreeningWorker(
    ScreeningInbox queue,
    ProfileStore store,
    IServiceScopeFactory scopes,
    TimeProvider clock,
    IOptions<ScreeningOptions> options,
    ILogger<ScreeningWorker> logger) : BackgroundService
{
    private static readonly Meter Meter = new("Screening");
    private static readonly Histogram<int> BatchSize = Meter.CreateHistogram<int>("screening.batch.size");
    private static readonly Counter<long> Screened = Meter.CreateCounter<long>("screening.payments");

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var settings = options.Value;
        var processor = new ScreeningProcessor(store, settings.Thresholds);
        var batch = new List<WorkItem>(settings.MaxBatch);
        try
        {
            while (await queue.Reader.WaitToReadAsync(stoppingToken))
            {
                batch.Clear();
                while (batch.Count < settings.MaxBatch && queue.Reader.TryRead(out var item))
                {
                    batch.Add(item);
                }

                await RunBatchAsync(processor, batch, settings, stoppingToken);
            }
        }
        catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
        {
            // Shutting down.
        }
    }

    private async Task RunBatchAsync(ScreeningProcessor processor, List<WorkItem> batch, ScreeningOptions settings, CancellationToken ct)
    {
        try
        {
            await using var scope = scopes.CreateAsyncScope();
            var db = scope.ServiceProvider.GetRequiredService<ScreeningDbContext>();
            if (!store.Warm)
            {
                await store.WarmAsync(db, clock.GetUtcNow(), settings.LookBack, ct);
                LogWarmed(store.CustomerCount);
            }

            var results = await processor.ProcessAsync(db, batch, ct);
            BatchSize.Record(batch.Count);
            foreach (var r in results)
            {
                if (r.Outcome is not null)
                {
                    Screened.Add(1);
                    r.Work.Done.TrySetResult(r.Outcome);
                }
                else
                {
                    r.Work.Done.TrySetException(r.Error!);
                }
            }
        }
        catch (Exception e) when (e is not OperationCanceledException)
        {
            // Memory may now be ahead of the database; rebuild it from the database before the next batch.
            store.Reset();
            LogBatchFailed(e, batch.Count);
            foreach (var work in batch.OfType<ScreenWork>())
            {
                work.Done.TrySetException(e);
            }
        }
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Behaviour store warmed with {Customers} customers")]
    private partial void LogWarmed(int customers);

    [LoggerMessage(Level = LogLevel.Error, Message = "Screening batch of {Count} failed; behaviour store will be rebuilt")]
    private partial void LogBatchFailed(Exception error, int count);
}
