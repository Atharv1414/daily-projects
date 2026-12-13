using System.Threading.Channels;
using AdDecisioning.Application.Persistence;
using AdDecisioning.Domain;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace AdDecisioning.Application.Services;

/// <summary>Work for the single database writer, in arrival order.</summary>
public abstract record WriteItem;

public sealed record DecisionWrite(Decision Decision, string HouseholdId, DateTimeOffset At) : WriteItem;

public sealed record BeaconBatch(IReadOnlyList<(string DecisionId, int Slot)> Beacons) : WriteItem;

/// <summary>Completes once everything queued before it has been written; used by tests and shutdown.</summary>
public sealed record FlushMarker(TaskCompletionSource Done) : WriteItem;

/// <summary>
/// One bounded channel feeds one writer. A single queue keeps a decision ahead of the beacons for it,
/// so the impression's foreign key to its decision slot always resolves; one writer keeps SQLite
/// free of write contention. Bounded so that a slow disk pushes back on callers instead of growing
/// memory without limit.
/// </summary>
public sealed class WriteChannel(IOptions<AdServerOptions> options)
{
    private readonly Channel<WriteItem> _channel = Channel.CreateBounded<WriteItem>(new BoundedChannelOptions(options.Value.WriteChannelCapacity)
    {
        SingleReader = true,
        FullMode = BoundedChannelFullMode.Wait,
    });

    public ChannelReader<WriteItem> Reader => _channel.Reader;

    public int Count => _channel.Reader.Count;

    public bool TryWrite(WriteItem item) => _channel.Writer.TryWrite(item);

    /// <summary>Waits briefly for room. False means the writer is overloaded.</summary>
    public async Task<bool> WriteAsync(WriteItem item, TimeSpan timeout, CancellationToken ct)
    {
        if (_channel.Writer.TryWrite(item))
        {
            return true;
        }

        using var cts = CancellationTokenSource.CreateLinkedTokenSource(ct);
        cts.CancelAfter(timeout);
        try
        {
            await _channel.Writer.WriteAsync(item, cts.Token);
            return true;
        }
        catch (OperationCanceledException) when (!ct.IsCancellationRequested)
        {
            return false;
        }
    }

    public async Task FlushAsync(CancellationToken ct = default)
    {
        var done = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        await _channel.Writer.WriteAsync(new FlushMarker(done), ct);
        await done.Task.WaitAsync(ct);
    }
}

/// <summary>Drains the write queue in batches; confirms ledger reservations for newly stored impressions.</summary>
public sealed partial class WriterWorker(WriteChannel queue, AdStore store, EngineState state, TimeProvider clock, IOptions<AdServerOptions> options, ILogger<WriterWorker> logger) : BackgroundService
{
    private readonly int _batch = options.Value.WriteBatchSize;

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var reader = queue.Reader;
        var items = new List<WriteItem>(_batch);
        try
        {
            while (await reader.WaitToReadAsync(stoppingToken))
            {
                items.Clear();
                while (items.Count < _batch && reader.TryRead(out var item))
                {
                    items.Add(item);
                }

                await ProcessAsync(items, stoppingToken);
            }
        }
        catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
        {
            // Host is stopping.
        }
    }

    internal async Task ProcessAsync(IReadOnlyList<WriteItem> items, CancellationToken ct)
    {
        var decisions = new List<(Decision, string, DateTimeOffset)>();
        var beacons = new List<(string, int)>();
        foreach (var item in items)
        {
            switch (item)
            {
                case DecisionWrite d:
                    if (beacons.Count > 0)
                    {
                        await FlushBeaconsAsync(beacons, ct);
                    }

                    decisions.Add((d.Decision, d.HouseholdId, d.At));
                    break;
                case BeaconBatch b:
                    if (decisions.Count > 0)
                    {
                        await FlushDecisionsAsync(decisions, ct);
                    }

                    beacons.AddRange(b.Beacons);
                    break;
                case FlushMarker f:
                    await FlushDecisionsAsync(decisions, ct);
                    await FlushBeaconsAsync(beacons, ct);
                    f.Done.TrySetResult();
                    break;
            }
        }

        await FlushDecisionsAsync(decisions, ct);
        await FlushBeaconsAsync(beacons, ct);
    }

    private async Task FlushDecisionsAsync(List<(Decision, string, DateTimeOffset)> decisions, CancellationToken ct)
    {
        if (decisions.Count == 0)
        {
            return;
        }

        await store.SaveDecisionsAsync(decisions, ct);
        decisions.Clear();
    }

    private async Task FlushBeaconsAsync(List<(string DecisionId, int Slot)> beacons, CancellationToken ct)
    {
        if (beacons.Count == 0)
        {
            return;
        }

        var withLate = beacons
            .Select(b => (b.DecisionId, b.Slot, !state.Ledger.IsReserved(DecisionEngine.ReservationKey(b.DecisionId, b.Slot))))
            .ToList();
        var results = await store.SaveBeaconsAsync(withLate, clock.GetUtcNow(), ct);
        var unknown = 0;
        foreach (var (decisionId, slot, line, outcome) in results)
        {
            switch (outcome)
            {
                case BeaconWrite.Inserted:
                    state.Ledger.Confirm(DecisionEngine.ReservationKey(decisionId, slot), line!);
                    break;
                case BeaconWrite.UnknownSlot:
                    unknown++;
                    break;
            }
        }

        if (unknown > 0)
        {
            LogUnknown(logger, unknown);
        }

        beacons.Clear();
    }

    [LoggerMessage(Level = LogLevel.Warning, Message = "Ignored {Count} beacons for unknown decision slots")]
    private static partial void LogUnknown(ILogger logger, int count);
}

/// <summary>Releases expired reservations, evicts idle households and forgets old request ids.</summary>
public sealed partial class SweeperWorker(EngineState state, DecisionService decisions, TimeProvider clock, IOptions<AdServerOptions> options, ILogger<SweeperWorker> logger) : BackgroundService
{
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using var timer = new PeriodicTimer(TimeSpan.FromSeconds(options.Value.SweepIntervalSeconds), clock);
        try
        {
            while (await timer.WaitForNextTickAsync(stoppingToken))
            {
                Sweep();
            }
        }
        catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
        {
            // Host is stopping.
        }
    }

    public (int Released, int Evicted, int Forgotten) Sweep()
    {
        var now = clock.GetUtcNow();
        var released = state.Ledger.ReleaseExpired(now);
        var evicted = state.Frequency.Evict(now);
        var forgotten = decisions.ForgetBefore(now.AddMinutes(-options.Value.RequestReplayMinutes));
        if (released + evicted + forgotten > 0)
        {
            LogSweep(logger, released, evicted, forgotten);
        }

        return (released, evicted, forgotten);
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Sweep released {Released} reservations, evicted {Evicted} households, forgot {Forgotten} request ids")]
    private static partial void LogSweep(ILogger logger, int released, int evicted, int forgotten);
}
