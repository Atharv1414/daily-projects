using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using OrderSaga.Application.Persistence;
using OrderSaga.Domain;

namespace OrderSaga.Application.Services;

public sealed record OrderView(
    Guid Id,
    string Status,
    string? CurrentAction,
    int Attempt,
    DateTimeOffset? NextAttemptAt,
    bool CancelRequested,
    bool Cancellable,
    string? FailureReason,
    string CustomerId,
    long TotalPence,
    string Total,
    string? PaymentId,
    string? ShipmentId,
    DateTimeOffset CreatedAt,
    DateTimeOffset? FinishedAt);

public sealed record PlaceResult(OrderView Order, bool Created);

/// <summary>The use cases behind the API: place, read, cancel and (for operators) resume.</summary>
public sealed class OrderService(SagaStore store, SagaMachine machine, TimeProvider time)
{
    public async Task<PlaceResult> PlaceAsync(string? idempotencyKey, OrderRequest request, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(request);
        if (string.IsNullOrWhiteSpace(idempotencyKey) || idempotencyKey.Length > 100)
        {
            throw new ValidationException(
                "An Idempotency-Key header is required.",
                new Dictionary<string, string[]> { ["Idempotency-Key"] = ["Send a unique key (1 to 100 characters) per checkout attempt."] });
        }

        var catalogue = await store.CatalogueAsync(ct);
        var (order, errors) = OrderPricing.Price(request, catalogue);
        if (order is null)
        {
            throw new ValidationException("The order is not valid.", errors);
        }

        var hash = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(JsonSerializer.Serialize(request, SagaStore.Json))));
        var (record, created) = await store.CreateAsync(idempotencyKey, hash, order, SagaState.Start(Guid.NewGuid(), time.GetUtcNow()), ct);
        return new PlaceResult(View(record), created);
    }

    public async Task<OrderView> GetAsync(Guid id, CancellationToken ct = default) => View(await RequireAsync(id, ct));

    public async Task<IReadOnlyList<TimelineEntry>> TimelineAsync(Guid id, CancellationToken ct = default)
    {
        await RequireAsync(id, ct);
        return await store.TimelineAsync(id, ct);
    }

    public async Task<OrderView> CancelAsync(Guid id, CancellationToken ct = default)
    {
        var record = await RequireAsync(id, ct);
        if (record.State.CancelRequested && record.State.IsActive)
        {
            return View(record);
        }

        if (!machine.CanCancel(record.State) || !await store.RequestCancelAsync(id, machine.Definition.PivotIndex, time.GetUtcNow(), ct))
        {
            throw new OrderSagaException(ErrorKind.Conflict, record.State.IsTerminal
                ? $"The order is already {record.State.Status}."
                : "Payment has been (or may have been) taken: this order can no longer be cancelled, only returned.");
        }

        return View(await RequireAsync(id, ct));
    }

    public async Task<OrderView> ResumeAsync(Guid id, string operatorName, CancellationToken ct = default)
    {
        var record = await RequireAsync(id, ct);
        if (record.State.Status != SagaStatus.Stuck)
        {
            throw new OrderSagaException(ErrorKind.Conflict, $"Only stuck sagas can be resumed; this one is {record.State.Status}.");
        }

        var transition = machine.Resume(record.State, time.GetUtcNow(), operatorName);
        if (!await store.ResumeAsync(transition, record.State.Version, ct))
        {
            throw new OrderSagaException(ErrorKind.Conflict, "Someone else changed this saga first. Reload and try again.");
        }

        return View(await RequireAsync(id, ct));
    }

    public async Task<IReadOnlyList<OrderView>> ListAsync(SagaStatus? status, DateTimeOffset? before, int limit, CancellationToken ct = default)
    {
        if (limit is < 1 or > 200)
        {
            throw new ValidationException("Bad page size.", new Dictionary<string, string[]> { ["limit"] = ["Between 1 and 200."] });
        }

        return [.. (await store.ListAsync(status, before, limit, ct)).Select(View)];
    }

    private async Task<SagaRecord> RequireAsync(Guid id, CancellationToken ct) =>
        await store.GetAsync(id, ct) ?? throw new OrderSagaException(ErrorKind.NotFound, $"No order {id}.");

    private OrderView View(SagaRecord r)
    {
        var s = r.State;
        var action = machine.NextAction(s);
        var current = s.Status == SagaStatus.Stuck
            ? machine.Definition[s.StepIndex].Name.ToString()
            : action is { } a ? (a.Compensation ? "Undo" : string.Empty) + a.Step : null;
        return new OrderView(
            s.Id,
            s.Status.ToString(),
            current,
            s.Attempt,
            s.IsActive ? s.NextAttemptAt : null,
            s.CancelRequested,
            machine.CanCancel(s) && !s.CancelRequested,
            s.FailureReason,
            r.CustomerId,
            r.Order.TotalPence,
            $"£{r.Order.TotalPence / 100m:N2}",
            s.Data.GetValueOrDefault("paymentId"),
            s.Data.GetValueOrDefault("shipmentId"),
            r.CreatedAt,
            r.FinishedAt);
    }
}
