using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using Timetabling.Application.Persistence;
using Timetabling.Domain;

namespace Timetabling.Application.Services;

/// <summary>
/// Drains the solve queue one job at a time (a solve uses a whole core; running several at once would only slow
/// each down). On start-up it re-queues jobs a crash left behind. Each job runs on the thread pool with its own
/// cancellation source, reports progress every few hundred thousand iterations and stores the result as a new
/// draft version.
/// </summary>
public sealed partial class SolveWorker(
    SolveRequests queue,
    TimetableStore store,
    IOptions<TimetablingOptions> options,
    TimeProvider clock,
    ILogger<SolveWorker> logger) : BackgroundService
{
    public override async Task StartAsync(CancellationToken cancellationToken)
    {
        foreach (var id in await store.RecoverJobsAsync(cancellationToken))
        {
            if (!queue.TryEnqueue(id))
            {
                LogQueueFullOnRecovery(logger, id);
            }
        }

        await base.StartAsync(cancellationToken);
    }

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        try
        {
            await foreach (var jobId in queue.Reader.ReadAllAsync(stoppingToken))
            {
                await RunJobAsync(jobId, stoppingToken);
            }
        }
        catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
        {
            // shutting down
        }
    }

    internal async Task RunJobAsync(string jobId, CancellationToken stoppingToken)
    {
        if (!await store.TryStartJobAsync(jobId, clock.GetUtcNow(), stoppingToken))
        {
            return; // cancelled while queued
        }

        using var source = queue.Register(jobId, stoppingToken);
        try
        {
            var job = await store.GetJobAsync(jobId, stoppingToken) ?? throw new InvalidOperationException("job vanished");
            var school = await store.GetSchoolAsync(job.SchoolId, stoppingToken) ?? throw new InvalidOperationException("school vanished");
            if (school.Summary.Fingerprint != job.Fingerprint)
            {
                await store.FinishJobAsync(jobId, "failed", null, null, "The school's data changed after this job was queued. Queue a new solve.", clock.GetUtcNow(), stoppingToken);
                return;
            }

            IReadOnlyList<Placement>? reference = null;
            if (job.BaseVersion is { } baseVersion)
            {
                reference = (await store.GetTimetableAsync(job.SchoolId, baseVersion, stoppingToken))?.Timetable.Placements;
            }

            var solverOptions = new SolverOptions
            {
                Seed = job.Seed,
                Iterations = job.Iterations,
                TimeLimit = TimeSpan.FromSeconds(options.Value.TimeLimitSeconds),
                ProgressEvery = options.Value.ProgressEvery,
            };
            var progress = new ProgressWriter(store, jobId);
            LogStarted(logger, jobId, job.SchoolId, job.Iterations);
            var result = await Task.Run(() => Solver.Solve(school.Problem, solverOptions, reference, progress, source.Token), source.Token);
            await progress.FlushAsync(stoppingToken);
            if (result.Stats.Cancelled)
            {
                await store.FinishJobAsync(jobId, "cancelled", null, result.Timetable.Cost.Total, "Cancelled while running.", clock.GetUtcNow(), stoppingToken);
                return;
            }

            var version = await store.SaveTimetableAsync(job.SchoolId, job.Fingerprint, job.BaseVersion, jobId, result.Timetable, result.Stats.Unplaced, result.Stats.Moved, clock.GetUtcNow(), stoppingToken);
            await store.FinishJobAsync(jobId, "succeeded", version, result.Timetable.Cost.Total, null, clock.GetUtcNow(), stoppingToken);
            LogFinished(logger, jobId, version, result.Timetable.Cost.Total, result.Stats.Unplaced, result.Stats.Elapsed.TotalMilliseconds);
        }
        catch (OperationCanceledException) when (source.IsCancellationRequested && !stoppingToken.IsCancellationRequested)
        {
            await store.FinishJobAsync(jobId, "cancelled", null, null, "Cancelled while running.", clock.GetUtcNow(), CancellationToken.None);
        }
        catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested)
        {
            throw; // left as 'running'; recovered as 'queued' on next start
        }
#pragma warning disable CA1031 // a failed job must be recorded, whatever the reason, so the worker keeps going
        catch (Exception e)
#pragma warning restore CA1031
        {
            LogFailed(logger, e, jobId);
            await store.FinishJobAsync(jobId, "failed", null, null, e.Message, clock.GetUtcNow(), CancellationToken.None);
        }
        finally
        {
            queue.Unregister(jobId);
        }
    }

    /// <summary>Solver progress arrives on the solver thread; it is written back without blocking the search.</summary>
    private sealed class ProgressWriter(TimetableStore store, string jobId) : IProgress<SolveProgress>
    {
        private Task _pending = Task.CompletedTask;
        private readonly Lock _gate = new();

        public void Report(SolveProgress value)
        {
            lock (_gate)
            {
                if (_pending.IsCompleted)
                {
                    _pending = store.UpdateProgressAsync(jobId, value.Iteration, value.BestCost, CancellationToken.None);
                }
            }
        }

        public Task FlushAsync(CancellationToken ct)
        {
            lock (_gate)
            {
                return _pending.WaitAsync(ct);
            }
        }
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Solve {JobId} started for {SchoolId} ({Iterations} iterations)")]
    private static partial void LogStarted(ILogger logger, string jobId, string schoolId, long iterations);

    [LoggerMessage(Level = LogLevel.Information, Message = "Solve {JobId} stored version {Version}: cost {Cost}, unplaced {Unplaced}, {Milliseconds:F0} ms")]
    private static partial void LogFinished(ILogger logger, string jobId, int version, int cost, int unplaced, double milliseconds);

    [LoggerMessage(Level = LogLevel.Error, Message = "Solve {JobId} failed")]
    private static partial void LogFailed(ILogger logger, Exception exception, string jobId);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Queue full while recovering job {JobId}; it stays queued in the database")]
    private static partial void LogQueueFullOnRecovery(ILogger logger, string jobId);
}
