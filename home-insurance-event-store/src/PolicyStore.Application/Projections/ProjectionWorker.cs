using System.Threading.Channels;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using PolicyStore.EventStore;

namespace PolicyStore.Application.Projections;

/// <summary>
/// Keeps projections close to the head. An append nudges the worker through a one-slot channel (extra nudges
/// are dropped, since one catch-up covers them all); a slow poll is the fallback in case a nudge is missed.
/// </summary>
public sealed partial class ProjectionWorker : BackgroundService
{
    private readonly ProjectionEngine _engine;
    private readonly IOptions<PolicyStoreOptions> _options;
    private readonly ILogger<ProjectionWorker> _logger;
    private readonly Channel<long> _nudges = Channel.CreateBounded<long>(new BoundedChannelOptions(1) { FullMode = BoundedChannelFullMode.DropWrite });

    public ProjectionWorker(ProjectionEngine engine, SqliteEventStore store, IOptions<PolicyStoreOptions> options, ILogger<ProjectionWorker> logger)
    {
        ArgumentNullException.ThrowIfNull(store);
        _engine = engine;
        _options = options;
        _logger = logger;
        store.Appended += position => _nudges.Writer.TryWrite(position);
    }

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        while (!stoppingToken.IsCancellationRequested)
        {
            try
            {
                await _engine.CatchUpAsync(stoppingToken).ConfigureAwait(false);
            }
            catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
            {
                return;
            }
#pragma warning disable CA1031 // a failed batch is logged and retried on the next tick; the worker must not die
            catch (Exception ex)
#pragma warning restore CA1031
            {
                LogFailed(_logger, ex);
            }

            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(stoppingToken);
            timeout.CancelAfter(_options.Value.ProjectionPollInterval);
            try
            {
                await _nudges.Reader.ReadAsync(timeout.Token).ConfigureAwait(false);
            }
            catch (OperationCanceledException) when (!stoppingToken.IsCancellationRequested)
            {
                // Poll interval elapsed with no nudge: catch up anyway.
            }
            catch (OperationCanceledException)
            {
                return;
            }
        }
    }

    [LoggerMessage(Level = LogLevel.Error, Message = "Projection catch-up failed; will retry")]
    private static partial void LogFailed(ILogger logger, Exception exception);
}
