using System.Collections.Concurrent;
using System.Threading.Channels;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace SmartCharging.Application.Services;

/// <summary>
/// Coalescing re-plan requests. A burst of meter values for one site becomes a single queued request:
/// a site is only written to the channel if it is not already pending.
/// </summary>
public sealed class ReplanRequests
{
    private readonly Channel<string> _channel = Channel.CreateUnbounded<string>(new UnboundedChannelOptions { SingleReader = true });
    private readonly ConcurrentDictionary<string, byte> _pending = new(StringComparer.Ordinal);
    private long _requested;
    private long _coalesced;

    public long Requested => Interlocked.Read(ref _requested);

    public long Coalesced => Interlocked.Read(ref _coalesced);

    public void Request(string siteId)
    {
        Interlocked.Increment(ref _requested);
        if (_pending.TryAdd(siteId, 0))
        {
            _channel.Writer.TryWrite(siteId);
        }
        else
        {
            Interlocked.Increment(ref _coalesced);
        }
    }

    internal ChannelReader<string> Reader => _channel.Reader;

    /// <summary>Called just before planning, so requests that arrive during the run queue another one.</summary>
    internal void Taken(string siteId) => _pending.TryRemove(siteId, out _);
}

/// <summary>Background service that drains the queue, waits a short debounce, then re-plans the site.</summary>
public sealed partial class ReplanWorker(
    ReplanRequests queue,
    PlanningService planning,
    IOptions<ChargingOptions> options,
    ILogger<ReplanWorker> logger) : BackgroundService
{
    public long Runs { get; private set; }

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        var debounce = TimeSpan.FromMilliseconds(options.Value.ReplanDebounceMilliseconds);
        try
        {
            await foreach (var siteId in queue.Reader.ReadAllAsync(stoppingToken))
            {
                if (debounce > TimeSpan.Zero)
                {
                    await Task.Delay(debounce, stoppingToken);
                }

                queue.Taken(siteId);
                for (var attempt = 1; attempt <= 3; attempt++)
                {
                    try
                    {
                        await planning.ReplanAsync(siteId, ct: stoppingToken);
                        Runs++;
                        break;
                    }
                    catch (Exception e) when (e is not OperationCanceledException && attempt < 3)
                    {
                        LogRetry(logger, siteId, attempt, e.Message);
                        await Task.Delay(TimeSpan.FromMilliseconds(100 * attempt * attempt), stoppingToken);
                    }
                    catch (Exception e) when (e is not OperationCanceledException)
                    {
                        // Keep serving: the last good plan stays live and chargers fall back if it goes stale.
                        LogGaveUp(logger, siteId, e.Message);
                    }
                }
            }
        }
        catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
        {
            // Normal shutdown.
        }
    }

    [LoggerMessage(Level = LogLevel.Warning, Message = "Re-plan of {SiteId} failed (attempt {Attempt}): {Reason}")]
    private static partial void LogRetry(ILogger logger, string siteId, int attempt, string reason);

    [LoggerMessage(Level = LogLevel.Error, Message = "Re-plan of {SiteId} gave up: {Reason}")]
    private static partial void LogGaveUp(ILogger logger, string siteId, string reason);
}
