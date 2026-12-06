using MobileRating.Application.Persistence;
using MobileRating.Domain;

namespace MobileRating.Application.Services;

/// <summary>Remaining allowance and charges so far for one subscriber in one cycle (what a customer-care agent sees).</summary>
public sealed record Balance(
    string Msisdn,
    string Cycle,
    string PlanCode,
    long? MinutesRemaining,
    int? TextsRemaining,
    decimal? DataMbRemaining,
    decimal EuDataMbUsed,
    decimal ChargesToDate,
    decimal? SpendCap,
    bool CapReached,
    int RecordsRated);

/// <summary>A page of results with the total count.</summary>
public sealed record PagedResult<T>(IReadOnlyList<T> Items, int Page, int PageSize, int Total);

/// <summary>Subscriber set-up and read models.</summary>
public sealed class AccountService(Database database)
{
    public async Task<Subscriber> UpsertAsync(Subscriber subscriber, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(subscriber);
        var errors = new List<string>();
        if (PlanCatalogue.Find(subscriber.PlanCode) is null)
        {
            errors.Add($"unknown plan '{subscriber.PlanCode}'");
        }

        if (subscriber.SpendCap is < 0 or > 1000)
        {
            errors.Add("spendCap must be between £0 and £1,000");
        }

        if (!UsageValidator.IsUkMobile(subscriber.Msisdn))
        {
            errors.Add("msisdn must be a UK mobile number in international format (447xxxxxxxxx)");
        }

        if (errors.Count > 0)
        {
            throw new ValidationException("Invalid subscriber", errors);
        }

        await using var connection = await database.OpenAsync(ct);
        await RatingStore.UpsertSubscriberAsync(connection, null, subscriber, ct);
        return subscriber;
    }

    public async Task<Balance> GetBalanceAsync(string msisdn, BillingCycle cycle, CancellationToken ct = default)
    {
        await using var connection = await database.OpenAsync(ct);
        var subscriber = await RatingStore.GetSubscriberAsync(connection, null, msisdn, ct)
            ?? throw new NotFoundException($"Subscriber {msisdn} not found");
        var plan = PlanCatalogue.Find(subscriber.PlanCode)!;
        var state = await RatingStore.GetStateAsync(connection, null, msisdn, cycle, ct) ?? new CycleState();
        var a = plan.Allowances;
        return new Balance(
            msisdn,
            cycle.ToString(),
            plan.Code,
            a.UnlimitedMinutes ? null : Math.Max(0, a.Minutes - (long)Math.Ceiling(state.VoiceSecondsUsed / 60.0)),
            a.UnlimitedTexts ? null : Math.Max(0, a.Texts - state.TextsUsed),
            a.UnlimitedData ? null : Math.Round(Math.Max(0, a.DataMb - (decimal)state.DataBytesUsed / Rater.BytesPerMb), 2),
            Math.Round((decimal)state.EuDataBytesUsed / Rater.BytesPerMb, 2),
            BillCalculator.Pence(state.ChargesToDate),
            subscriber.SpendCap,
            state.CapReached,
            state.EventsRated);
    }

    public async Task<PagedResult<RatedEvent>> GetRatedAsync(string msisdn, BillingCycle cycle, int page, int pageSize, CancellationToken ct = default)
    {
        if (page < 1 || pageSize is < 1 or > 500)
        {
            throw new ValidationException("Invalid paging", ["page must be ≥ 1 and pageSize 1-500"]);
        }

        await using var connection = await database.OpenAsync(ct);
        _ = await RatingStore.GetSubscriberAsync(connection, null, msisdn, ct) ?? throw new NotFoundException($"Subscriber {msisdn} not found");
        var (items, total) = await RatingStore.RatedPageAsync(connection, msisdn, cycle, page, pageSize, ct);
        return new PagedResult<RatedEvent>(items, page, pageSize, total);
    }
}
