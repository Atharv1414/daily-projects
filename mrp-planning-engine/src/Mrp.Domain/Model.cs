namespace Mrp.Domain;

/// <summary>Whether an item is made in the factory (works order) or bought in (purchase order).</summary>
public enum Sourcing
{
    Make,
    Buy,
}

/// <summary>Independent demand is either a firm customer order or a sales forecast.</summary>
public enum DemandKind
{
    SalesOrder,
    Forecast,
}

/// <summary>An item master record: everything the netting logic needs to know about one part number.</summary>
/// <param name="Code">Part number, unique.</param>
/// <param name="Description">Human-readable name.</param>
/// <param name="Sourcing">Make or buy.</param>
/// <param name="LeadTimeDays">Working days from release to receipt.</param>
/// <param name="OnHand">Physical stock at the start of the horizon.</param>
/// <param name="Allocated">Stock already promised to issued works orders (not available to plan).</param>
/// <param name="SafetyStock">Projected stock the plan tries never to fall below.</param>
/// <param name="UnitCost">Standard cost in pounds, used for EOQ and for valuing the plan.</param>
/// <param name="Lot">Lot-sizing rule.</param>
public sealed record Item(
    string Code,
    string Description,
    Sourcing Sourcing,
    int LeadTimeDays,
    decimal OnHand,
    decimal Allocated,
    decimal SafetyStock,
    decimal UnitCost,
    LotPolicy Lot)
{
    public decimal Available => OnHand - Allocated;
}

/// <summary>One parent-component relationship. Effectivity dates let engineering changes phase in.</summary>
/// <param name="Parent">Parent part number.</param>
/// <param name="Component">Component part number.</param>
/// <param name="QuantityPer">Components consumed per parent made.</param>
/// <param name="ScrapRate">Expected fraction lost in assembly, 0 to below 1.</param>
/// <param name="EffectiveFrom">First release date the line applies to (inclusive), or null for always.</param>
/// <param name="EffectiveTo">Last release date the line applies to (exclusive), or null for always.</param>
public sealed record BomLine(
    string Parent,
    string Component,
    decimal QuantityPer,
    decimal ScrapRate = 0m,
    DateOnly? EffectiveFrom = null,
    DateOnly? EffectiveTo = null)
{
    public bool IsEffectiveOn(DateOnly date) =>
        (EffectiveFrom is null || date >= EffectiveFrom) && (EffectiveTo is null || date < EffectiveTo);

    /// <summary>
    /// Gross component quantity for a parent quantity, grossed up for scrap. Rounded to 4 decimal
    /// places so that balances add up exactly (1 / 0.97 has no finite decimal form).
    /// </summary>
    public decimal Extend(decimal parentQuantity) => decimal.Round(parentQuantity * QuantityPer / (1m - ScrapRate), 4, MidpointRounding.AwayFromZero);
}

/// <summary>Independent demand on a finished good (or a spare part sold directly).</summary>
public sealed record Demand(string Id, string Item, DateOnly Due, decimal Quantity, DemandKind Kind);

/// <summary>An open purchase or works order: supply that already exists and can only be rescheduled.</summary>
public sealed record ScheduledReceipt(string Id, string Item, DateOnly Due, decimal Quantity);

/// <summary>A work centre with its weekly capacity.</summary>
/// <param name="Code">Work centre code.</param>
/// <param name="Description">Name.</param>
/// <param name="HoursPerDay">Paid hours per working day across all machines and crews.</param>
/// <param name="Efficiency">Fraction of paid hours that produce standard hours.</param>
public sealed record WorkCentre(string Code, string Description, decimal HoursPerDay, decimal Efficiency);

/// <summary>One routing step: how long a made item spends at a work centre.</summary>
public sealed record Operation(string Item, int Sequence, string WorkCentre, decimal SetupHours, decimal RunHoursPerUnit);

/// <summary>Planner-controlled settings for a run.</summary>
/// <param name="Start">First day of the horizon. Buckets start on this date and are seven days long.</param>
/// <param name="Weeks">Number of weekly buckets.</param>
/// <param name="RescheduleInWeeks">How far ahead an open order may be pulled in before a new order is planned instead.</param>
/// <param name="RescheduleOutDampingWeeks">Do not suggest pushing an order out by this many weeks or fewer.</param>
/// <param name="ForecastConsumption">If true, a bucket's independent demand is the greater of orders and forecast.</param>
public sealed record PlanningSettings(
    DateOnly Start,
    int Weeks = 26,
    int RescheduleInWeeks = 4,
    int RescheduleOutDampingWeeks = 0,
    bool ForecastConsumption = true)
{
    public DateOnly BucketStart(int bucket) => Start.AddDays(7 * bucket);

    /// <summary>Bucket index for a date; dates before the start are past due and land in bucket 0.</summary>
    public int BucketOf(DateOnly date)
    {
        var days = date.DayNumber - Start.DayNumber;
        return days < 0 ? 0 : Math.Min(days / 7, Weeks - 1);
    }

    public bool IsBeyondHorizon(DateOnly date) => date.DayNumber - Start.DayNumber >= 7 * Weeks;
}

/// <summary>Everything one MRP run reads. Immutable, so a run is a pure function of its inputs.</summary>
public sealed record PlanningInputs(
    IReadOnlyList<Item> Items,
    IReadOnlyList<BomLine> Bom,
    IReadOnlyList<Demand> Demands,
    IReadOnlyList<ScheduledReceipt> Receipts,
    IReadOnlyList<WorkCentre> WorkCentres,
    IReadOnlyList<Operation> Routings,
    PlanningSettings Settings);

/// <summary>A rule broken by the inputs (bad BOM, unknown item, impossible quantity).</summary>
public class DomainException(string message) : Exception(message);

/// <summary>The bill of materials loops back on itself, so explosion would never end.</summary>
public sealed class BomCycleException(IReadOnlyList<string> cycle)
    : DomainException($"Bill of materials contains a cycle: {string.Join(" -> ", cycle)}")
{
    public IReadOnlyList<string> Cycle { get; } = cycle;
}

/// <summary>An item code that is not in the item master.</summary>
public sealed class UnknownItemException(string item) : DomainException($"Unknown item {item}.")
{
    public string Item { get; } = item;
}
