using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using MobileRating.Application.Persistence;
using MobileRating.Domain;

namespace MobileRating.Application.Services;

/// <summary>A record that could not be accepted, with the reasons.</summary>
public sealed record Rejection(string Source, string EventId, IReadOnlyList<string> Errors);

/// <summary>What happened to a batch of records.</summary>
public sealed record IngestResult(int Accepted, int Duplicates, int LateRecords, int Rerates, IReadOnlyList<Rejection> Rejected)
{
    public static readonly IngestResult Empty = new(0, 0, 0, 0, []);

    /// <summary>Records re-rated because an out-of-order record forced a cycle replay.</summary>
    public int Replayed { get; init; }

    public IngestResult Merge(IngestResult other) => new(
        Accepted + other.Accepted,
        Duplicates + other.Duplicates,
        LateRecords + other.LateRecords,
        Rerates + other.Rerates,
        [.. Rejected, .. other.Rejected])
    {
        Replayed = Replayed + other.Replayed,
    };
}

/// <summary>
/// Accepts usage records, stores them idempotently and rates them against each subscriber's cycle state.
/// <list type="bullet">
/// <item>Each batch is one <c>BEGIN IMMEDIATE</c> transaction, so two writers can never rate against the same
/// allowance at the same time.</item>
/// <item>A record older than the last one rated in an open cycle triggers a deterministic re-rate of that cycle,
/// so the result never depends on delivery order.</item>
/// <item>A record for a cycle that has already been billed is rated against that cycle's final state and billed as a
/// late adjustment on the next open cycle; issued bills are never changed.</item>
/// </list>
/// </summary>
public sealed partial class RatingService(Database database, IOptions<RatingOptions> options, TimeProvider clock, ILogger<RatingService> logger)
{
    private readonly int _busyRetries = options.Value.BusyRetries;

    public async Task<IngestResult> IngestAsync(IReadOnlyCollection<UsageEvent> events, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(events);
        var now = clock.GetUtcNow();
        var rejected = new List<Rejection>();
        var valid = new List<UsageEvent>(events.Count);
        foreach (var e in events)
        {
            var errors = UsageValidator.Validate(e, now);
            if (errors.Count > 0)
            {
                rejected.Add(new Rejection(e.Source, e.EventId, errors));
            }
            else
            {
                valid.Add(e);
            }
        }

        if (valid.Count == 0)
        {
            return new IngestResult(0, 0, 0, 0, rejected);
        }

        await using var connection = await database.OpenAsync(ct);
        var rated = await WithBusyRetryAsync(() => RateBatchAsync(connection, valid, now, ct), ct);
        return new IngestResult(0, 0, 0, 0, rejected).Merge(rated);
    }

    /// <summary>
    /// The whole batch is one <c>BEGIN IMMEDIATE</c> transaction: the write lock is taken up front, so no other
    /// writer can rate against the same allowance, and a crash leaves either all of the batch or none of it.
    /// </summary>
    private async Task<IngestResult> RateBatchAsync(SqliteConnection connection, List<UsageEvent> valid, DateTimeOffset now, CancellationToken ct)
    {
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(System.Data.IsolationLevel.Serializable, ct);
        var closed = await RatingStore.ClosedCyclesAsync(connection, tx, ct);
        await using var writer = new BatchWriter(connection, tx);
        var result = IngestResult.Empty;
        foreach (var group in valid.GroupBy(e => e.Msisdn, StringComparer.Ordinal))
        {
            result = result.Merge(await RateSubscriberAsync(connection, tx, writer, group.Key, [.. group], closed, now, ct));
        }

        await tx.CommitAsync(ct);
        return result;
    }

    private async Task<IngestResult> RateSubscriberAsync(
        SqliteConnection connection, SqliteTransaction tx, BatchWriter writer, string msisdn, List<UsageEvent> batch, HashSet<BillingCycle> closed, DateTimeOffset now, CancellationToken ct)
    {
        var subscriber = await RatingStore.GetSubscriberAsync(connection, tx, msisdn, ct);
        if (subscriber is null || PlanCatalogue.Find(subscriber.PlanCode) is not { } plan)
        {
            return new IngestResult(0, 0, 0, 0, [.. batch.Select(e => new Rejection(e.Source, e.EventId, ["unknown subscriber"]))]);
        }

        var fresh = new List<(UsageEvent Event, BillingCycle Cycle)>();
        var duplicates = 0;
        foreach (var e in batch)
        {
            var cycle = BillingCycle.For(e.StartedAt);
            if (await writer.TryInsertUsageAsync(e, cycle, now, ct))
            {
                fresh.Add((e, cycle));
            }
            else
            {
                duplicates++;
            }
        }

        int late = 0, rerates = 0, replayed = 0;
        foreach (var cycleGroup in fresh.GroupBy(f => f.Cycle).OrderBy(g => g.Key))
        {
            var cycle = cycleGroup.Key;
            var ordered = cycleGroup.Select(f => f.Event).OrderBy(e => e.StartedAt).ThenBy(e => e.EventId, StringComparer.Ordinal).ToList();
            var state = await RatingStore.GetStateAsync(connection, tx, msisdn, cycle, ct) ?? new CycleState();
            var isClosed = closed.Contains(cycle);
            var billCycle = isClosed ? NextOpen(cycle, closed) : cycle;

            if (!isClosed && state.IsOutOfOrder(ordered[0]))
            {
                // Replay the whole cycle from scratch in event-time order. Deterministic, so the outcome equals
                // what in-order delivery would have produced.
                var all = await RatingStore.UsageForCycleAsync(connection, tx, msisdn, cycle, ct);
                await RatingStore.DeleteRatedAsync(connection, tx, msisdn, cycle, ct);
                state = new CycleState();
                ordered = all;
                rerates++;
                replayed += all.Count;
                await RatingStore.LogRerateAsync(connection, tx, msisdn, cycle, "out-of-order record", all.Count, ct);
                LogRerate(logger, msisdn, cycle, all.Count);
            }

            if (isClosed)
            {
                late += ordered.Count;
            }

            foreach (var e in ordered)
            {
                var rated = Rater.Rate(e, plan, subscriber, state);
                await writer.InsertRatedAsync(rated, cycle, billCycle, ct);
            }

            await RatingStore.SaveStateAsync(connection, tx, msisdn, cycle, state, ct);
        }

        return new IngestResult(fresh.Count, duplicates, late, rerates, []) { Replayed = replayed };
    }

    private static BillingCycle NextOpen(BillingCycle cycle, HashSet<BillingCycle> closed)
    {
        var next = cycle.Next();
        while (closed.Contains(next))
        {
            next = next.Next();
        }

        return next;
    }

    private async Task<T> WithBusyRetryAsync<T>(Func<Task<T>> action, CancellationToken ct)
    {
        for (var attempt = 0; ; attempt++)
        {
            try
            {
                return await action();
            }
            catch (SqliteException ex) when (ex.SqliteErrorCode is 5 or 6 && attempt < _busyRetries)
            {
                // SQLITE_BUSY / SQLITE_LOCKED after busy_timeout: back off with jitter and try the whole unit again.
                LogBusy(logger, attempt + 1);
                await Task.Delay(TimeSpan.FromMilliseconds(20 * (1 << attempt) + Random.Shared.Next(10)), ct);
            }
        }
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Re-rated {Msisdn} cycle {Cycle} ({Records} records) after an out-of-order record")]
    private static partial void LogRerate(ILogger logger, string msisdn, BillingCycle cycle, int records);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Database busy, retry {Attempt}")]
    private static partial void LogBusy(ILogger logger, int attempt);
}
