using System.Collections.Concurrent;
using System.Threading.Channels;
using Microsoft.Extensions.Options;
using Timetabling.Application.Persistence;

namespace Timetabling.Application.Services;

/// <summary>
/// A bounded queue of solve-job ids. When it is full, new requests are refused (HTTP 503) instead of queueing
/// unbounded work: a timetabler can retry, but a server that accepts everything eventually falls over.
/// Running jobs register a cancellation source here so DELETE can stop them mid-search.
/// </summary>
public sealed class SolveRequests
{
    private readonly Channel<string> _channel;
    private readonly ConcurrentDictionary<string, CancellationTokenSource> _running = new(StringComparer.Ordinal);

    public SolveRequests(IOptions<TimetablingOptions> options)
    {
        ArgumentNullException.ThrowIfNull(options);
        _channel = Channel.CreateBounded<string>(new BoundedChannelOptions(options.Value.QueueCapacity)
        {
            SingleReader = true,
            FullMode = BoundedChannelFullMode.Wait,
        });
    }

    public bool TryEnqueue(string jobId) => _channel.Writer.TryWrite(jobId);

    public int Count => _channel.Reader.Count;

    internal ChannelReader<string> Reader => _channel.Reader;

    internal CancellationTokenSource Register(string jobId, CancellationToken stopping)
    {
        var source = CancellationTokenSource.CreateLinkedTokenSource(stopping);
        _running[jobId] = source;
        return source;
    }

    internal void Unregister(string jobId)
    {
        if (_running.TryRemove(jobId, out var source))
        {
            source.Dispose();
        }
    }

    internal bool TryCancelRunning(string jobId)
    {
        if (_running.TryGetValue(jobId, out var source))
        {
            try
            {
                source.Cancel();
                return true;
            }
            catch (ObjectDisposedException)
            {
                return false;
            }
        }

        return false;
    }
}

public sealed record SolveOrder(int? Seed = null, long? Iterations = null, int? BaseVersion = null);

/// <summary>Accepts, looks up and cancels solve jobs. The work itself happens in <see cref="SolveWorker"/>.</summary>
public sealed class SolveService(
    TimetableStore store,
    SchoolService schools,
    SolveRequests queue,
    IOptions<TimetablingOptions> options,
    TimeProvider clock)
{
    public async Task<(SolveJob Job, bool Created)> EnqueueAsync(string schoolId, SolveOrder request, string? idempotencyKey, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(request);
        var (summary, _) = await schools.GetAsync(schoolId, ct);
        var iterations = request.Iterations ?? options.Value.DefaultIterations;
        var errors = new List<string>();
        if (iterations < 0 || iterations > options.Value.MaxIterations)
        {
            errors.Add($"iterations must be 0-{options.Value.MaxIterations}");
        }

        if (idempotencyKey is { Length: > 100 })
        {
            errors.Add("Idempotency-Key must be at most 100 characters");
        }

        if (request.BaseVersion is { } baseVersion && await store.GetTimetableAsync(schoolId, baseVersion, ct) is null)
        {
            errors.Add($"base version {baseVersion} does not exist");
        }

        if (errors.Count > 0)
        {
            throw new ValidationException("Invalid solve request.", errors);
        }

        var job = new SolveJob(
            Guid.NewGuid().ToString("N"),
            schoolId,
            "queued",
            request.Seed ?? 1,
            iterations,
            request.BaseVersion,
            summary.Fingerprint,
            0,
            null,
            null,
            null,
            clock.GetUtcNow(),
            null,
            null);
        var (stored, created) = await store.InsertJobAsync(job, idempotencyKey, ct);
        if (created && !queue.TryEnqueue(stored.Id))
        {
            await store.CancelQueuedJobAsync(stored.Id, clock.GetUtcNow(), ct);
            throw new BusyException("The solve queue is full. Try again in a minute.");
        }

        return (stored, created);
    }

    public async Task<SolveJob> GetAsync(string jobId, CancellationToken ct) =>
        await store.GetJobAsync(jobId, ct) ?? throw new NotFoundException($"Solve job {jobId} not found.");

    /// <summary>Cancels a queued job outright, or signals a running one to stop at its next check.</summary>
    public async Task<SolveJob> CancelAsync(string jobId, CancellationToken ct)
    {
        var job = await GetAsync(jobId, ct);
        if (job.Status is "succeeded" or "failed" or "cancelled")
        {
            throw new ConflictException($"Job {jobId} has already finished ({job.Status}).");
        }

        if (!await store.CancelQueuedJobAsync(jobId, clock.GetUtcNow(), ct))
        {
            queue.TryCancelRunning(jobId);
        }

        return await GetAsync(jobId, ct);
    }
}
