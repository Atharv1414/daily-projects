using Microsoft.Extensions.Options;
using Mrp.Application.Persistence;
using Mrp.Domain;

namespace Mrp.Application.Services;

/// <summary>A new customer order or forecast line, as posted to the API.</summary>
public sealed record NewDemand(string? Id, string? Item, DateOnly? Due, decimal? Quantity, DemandKind? Kind);

/// <summary>Validates and records the inputs planners change between runs.</summary>
public sealed class DemandService(MrpStore store, IOptions<MrpOptions> options)
{
    private const decimal MaxQuantity = 1_000_000m;

    public async Task<Demand> AddAsync(NewDemand request, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(request);
        var errors = new Dictionary<string, List<string>>();
        void Fail(string field, string message)
        {
            if (!errors.TryGetValue(field, out var list))
            {
                errors[field] = list = [];
            }

            list.Add(message);
        }

        if (string.IsNullOrWhiteSpace(request.Id) || request.Id.Length > 40 || !request.Id.All(ch => char.IsAsciiLetterOrDigit(ch) || ch is '-' or '_'))
        {
            Fail("id", "Required: up to 40 letters, digits, '-' or '_'.");
        }

        if (string.IsNullOrWhiteSpace(request.Item))
        {
            Fail("item", "Required.");
        }
        else if (!await store.ItemExistsAsync(request.Item, ct))
        {
            Fail("item", $"No item {request.Item}.");
        }

        var start = options.Value.PlanningStart;
        if (request.Due is null)
        {
            Fail("due", "Required.");
        }
        else if (request.Due < start.AddYears(-1) || request.Due > start.AddYears(3))
        {
            Fail("due", "Must be within a year before and three years after the planning start.");
        }

        if (request.Quantity is null or <= 0 or > MaxQuantity)
        {
            Fail("quantity", $"Must be more than 0 and at most {MaxQuantity:N0}.");
        }
        else if (decimal.Round(request.Quantity.Value, 3) != request.Quantity.Value)
        {
            Fail("quantity", "At most three decimal places.");
        }

        if (request.Kind is null || !Enum.IsDefined(request.Kind.Value))
        {
            Fail("kind", "Required: SalesOrder or Forecast.");
        }

        ValidationException.ThrowIfAny(errors);
        var demand = new Demand(request.Id!, request.Item!, request.Due!.Value, request.Quantity!.Value, request.Kind!.Value);
        return await store.AddDemandAsync(demand, ct) ? demand : throw new ConflictException($"Demand {demand.Id} already exists.");
    }

    public async Task DeleteAsync(string id, CancellationToken ct = default)
    {
        if (!await store.DeleteDemandAsync(id, ct))
        {
            throw new NotFoundException($"No demand {id}.");
        }
    }

    public async Task SetStockAsync(string item, decimal onHand, CancellationToken ct = default)
    {
        if (onHand is < 0 or > MaxQuantity)
        {
            throw new ValidationException(new Dictionary<string, string[]> { ["onHand"] = [$"Must be between 0 and {MaxQuantity:N0}."] });
        }

        if (!await store.SetStockAsync(item, onHand, ct))
        {
            throw new NotFoundException($"No item {item}.");
        }
    }
}
