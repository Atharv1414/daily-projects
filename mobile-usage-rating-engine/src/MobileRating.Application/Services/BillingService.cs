using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging;
using MobileRating.Application.Persistence;
using MobileRating.Domain;

namespace MobileRating.Application.Services;

/// <summary>Result of a bill run.</summary>
public sealed record BillRunSummary(string Cycle, int Bills, decimal Total, bool AlreadyClosed);

/// <summary>Closes a billing cycle and issues immutable bills. Closing the same cycle twice is a no-op.</summary>
public sealed partial class BillingService(Database database, TimeProvider clock, ILogger<BillingService> logger)
{
    public async Task<BillRunSummary> CloseCycleAsync(BillingCycle cycle, CancellationToken ct = default)
    {
        if (cycle >= BillingCycle.For(clock.GetUtcNow()))
        {
            throw new ConflictException($"Cycle {cycle} has not ended yet");
        }

        await using var connection = await database.OpenAsync(ct);
        await using var tx = (SqliteTransaction)await connection.BeginTransactionAsync(System.Data.IsolationLevel.Serializable, ct);
        if (await RatingStore.GetClosureAsync(connection, tx, cycle, ct) is { } existing)
        {
            return new BillRunSummary(cycle.ToString(), existing.Bills, existing.Total, AlreadyClosed: true);
        }

        var lastDay = cycle.FirstDay.AddDays(cycle.Days - 1);
        var count = 0;
        var total = 0m;
        foreach (var subscriber in await RatingStore.SubscribersJoinedByAsync(connection, tx, lastDay, ct))
        {
            var plan = PlanCatalogue.Find(subscriber.PlanCode) ?? throw new ConflictException($"Unknown plan {subscriber.PlanCode}");
            var events = await RatingStore.RatedForBillAsync(connection, tx, subscriber.Msisdn, cycle, ct);
            var bill = BillCalculator.Build(subscriber, plan, cycle, events);
            await RatingStore.InsertBillAsync(connection, tx, bill, ct);
            count++;
            total += bill.Total;
        }

        await RatingStore.InsertClosureAsync(connection, tx, cycle, count, total, ct);
        await tx.CommitAsync(ct);
        LogClosed(logger, cycle, count, total);
        return new BillRunSummary(cycle.ToString(), count, total, AlreadyClosed: false);
    }

    public async Task<Bill> GetBillAsync(string msisdn, BillingCycle cycle, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct);
        return await RatingStore.GetBillAsync(connection, msisdn, cycle, ct)
            ?? throw new NotFoundException($"No bill for {msisdn} in {cycle}");
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Closed cycle {Cycle}: {Bills} bills totalling £{Total}")]
    private static partial void LogClosed(ILogger logger, BillingCycle cycle, int bills, decimal total);
}
