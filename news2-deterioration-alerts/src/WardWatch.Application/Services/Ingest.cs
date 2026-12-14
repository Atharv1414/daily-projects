using System.Collections.Concurrent;
using System.Threading.Channels;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using WardWatch.Domain;

namespace WardWatch.Application.Services;

public enum BatchState
{
    Queued,
    Done,
    Failed,
}

public sealed record BatchStatus(Guid Id, string Device, int Count, BatchState State, IReadOnlyList<ItemOutcome> Outcomes, string? Error);

public sealed record IngestBatch(Guid Id, string Device, IReadOnlyList<Observation> Observations);

/// <summary>
/// Bedside monitors upload in batches. The queue is bounded: when scoring falls behind, uploads get 503 and the
/// monitor keeps its own buffer, instead of this service holding an unbounded backlog it may lose in a restart.
/// </summary>
public sealed class IngestBuffer(IOptions<WardWatchOptions> options)
{
    private const int KeepStatuses = 5000;
    private readonly Channel<IngestBatch> _channel = Channel.CreateBounded<IngestBatch>(new BoundedChannelOptions(options.Value.IngestBufferCapacity)
    {
        SingleReader = true,
        FullMode = BoundedChannelFullMode.Wait,
    });

    private readonly ConcurrentDictionary<Guid, BatchStatus> _statuses = new();
    private readonly ConcurrentQueue<Guid> _order = new();

    public ChannelReader<IngestBatch> Reader => _channel.Reader;

    public int Depth => _channel.Reader.Count;

    public BatchStatus Enqueue(string device, IReadOnlyList<Observation> observations)
    {
        ArgumentNullException.ThrowIfNull(observations);
        if (observations.Count == 0 || observations.Count > options.Value.MaxBatchSize)
        {
            throw new ValidationException("Bad batch size.", [$"a batch holds 1 to {options.Value.MaxBatchSize} observation sets"]);
        }

        var batch = new IngestBatch(Guid.NewGuid(), device, observations);
        var status = new BatchStatus(batch.Id, device, observations.Count, BatchState.Queued, [], null);
        Remember(status);
        if (!_channel.Writer.TryWrite(batch))
        {
            _statuses.TryRemove(batch.Id, out _);
            throw new OverloadedException("The ingest queue is full; keep the batch and retry.");
        }

        return status;
    }

    public BatchStatus? Status(Guid id) => _statuses.TryGetValue(id, out var s) ? s : null;

    internal void Complete(BatchStatus status) => _statuses[status.Id] = status;

    private void Remember(BatchStatus status)
    {
        _statuses[status.Id] = status;
        _order.Enqueue(status.Id);
        while (_order.Count > KeepStatuses && _order.TryDequeue(out var old))
        {
            _statuses.TryRemove(old, out _);
        }
    }
}

/// <summary>Drains the ingest queue, one batch at a time, in arrival order.</summary>
public sealed partial class IngestWorker(IngestBuffer queue, WardService ward, ILogger<IngestWorker> logger) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        await foreach (var batch in queue.Reader.ReadAllAsync(stoppingToken))
        {
            await ProcessAsync(batch, stoppingToken);
        }
    }

    internal async Task ProcessAsync(IngestBatch batch, CancellationToken ct)
    {
        try
        {
            var outcomes = await ward.RecordBatchAsync(batch.Observations, ct);
            queue.Complete(new BatchStatus(batch.Id, batch.Device, batch.Observations.Count, BatchState.Done, outcomes, null));
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            LogFailed(logger, batch.Id, ex);
            queue.Complete(new BatchStatus(batch.Id, batch.Device, batch.Observations.Count, BatchState.Failed, [], "Batch could not be saved; resend it (message ids make that safe)."));
        }
    }

    [LoggerMessage(Level = LogLevel.Error, Message = "Ingest batch {BatchId} failed")]
    private static partial void LogFailed(ILogger logger, Guid batchId, Exception exception);
}

/// <summary>Runs the alert clocks on a timer from the injected <see cref="TimeProvider"/>.</summary>
public sealed partial class SweeperWorker(WardService ward, TimeProvider clock, IOptions<WardWatchOptions> options, ILogger<SweeperWorker> logger) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using var timer = new PeriodicTimer(TimeSpan.FromSeconds(options.Value.SweepIntervalSeconds), clock);
        while (await timer.WaitForNextTickAsync(stoppingToken))
        {
            try
            {
                await ward.TickAsync(stoppingToken);
            }
            catch (Exception ex) when (ex is not OperationCanceledException)
            {
                LogSweepFailed(logger, ex);
            }
        }
    }

    [LoggerMessage(Level = LogLevel.Error, Message = "Escalation sweep failed; will retry on the next tick")]
    private static partial void LogSweepFailed(ILogger logger, Exception exception);
}
