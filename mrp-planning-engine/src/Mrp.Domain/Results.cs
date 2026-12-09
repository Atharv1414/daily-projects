namespace Mrp.Domain;

/// <summary>What raised a gross requirement: a customer order, a forecast, or a parent's planned order.</summary>
public enum RequirementSource
{
    SalesOrder,
    Forecast,
    ParentPlannedOrder,
}

/// <summary>One slice of gross requirement, kept with its origin so supply can be pegged back to it.</summary>
public sealed record Requirement(string Item, int Bucket, decimal Quantity, RequirementSource Source, string SourceId);

/// <summary>A recommended new order. Nothing exists in the factory until a planner firms it.</summary>
public sealed record PlannedOrder(
    string Id,
    string Item,
    Sourcing Sourcing,
    decimal Quantity,
    int ReceiptBucket,
    DateOnly ReceiptDate,
    DateOnly ReleaseDate,
    int ReleaseBucket,
    bool ReleasePastDue,
    decimal Value);

/// <summary>Kinds of action message, roughly in the order a planner works through them.</summary>
public enum ExceptionKind
{
    ReleasePastDue,
    RescheduleIn,
    RescheduleOut,
    Cancel,
    ReceiptPastDue,
    DemandBeyondHorizon,
}

/// <summary>An action message for the planner.</summary>
public sealed record ActionMessage(
    ExceptionKind Kind,
    string Item,
    string Reference,
    decimal Quantity,
    DateOnly? CurrentDate,
    DateOnly? SuggestedDate,
    string Text);

/// <summary>Supply <c>SupplyId</c> covers <c>Quantity</c> of the requirement raised by <c>Requirement.SourceId</c>.</summary>
public sealed record Peg(string SupplyId, string Item, Requirement Requirement, decimal Quantity);

/// <summary>A scheduled receipt and the bucket the plan wants it in.</summary>
public sealed record ReceiptPlacement(ScheduledReceipt Receipt, int OriginalBucket, int? PlannedBucket);

/// <summary>The classic MRP grid for one item, plus the orders and messages behind it.</summary>
public sealed record ItemPlan(
    string Item,
    int LowLevelCode,
    decimal StartingAvailable,
    decimal SafetyStock,
    decimal[] Gross,
    decimal[] ScheduledReceipts,
    decimal[] ProjectedAvailable,
    decimal[] NetRequirements,
    decimal[] PlannedReceipts,
    decimal[] PlannedReleases,
    IReadOnlyList<Requirement> Requirements,
    IReadOnlyList<ReceiptPlacement> Receipts,
    IReadOnlyList<PlannedOrder> PlannedOrders,
    IReadOnlyList<ActionMessage> Messages,
    IReadOnlyList<Peg> Pegs);

public enum RunMode
{
    Regenerative,
    NetChange,
}

/// <summary>The output of one MRP run.</summary>
public sealed class MrpResult
{
    private readonly Dictionary<string, List<Peg>> _pegsBySupply;

    internal MrpResult(
        PlanningSettings settings,
        RunMode mode,
        string bomFingerprint,
        IReadOnlyDictionary<string, ItemPlan> plans,
        IReadOnlyList<string> planningOrder,
        int itemsReplanned)
    {
        Settings = settings;
        Mode = mode;
        BomFingerprint = bomFingerprint;
        Plans = plans;
        ItemsReplanned = itemsReplanned;
        PlannedOrders = [.. planningOrder.SelectMany(i => plans[i].PlannedOrders)];
        Messages = [.. planningOrder.SelectMany(i => plans[i].Messages).OrderBy(m => m.Kind).ThenBy(m => m.Item, StringComparer.Ordinal)];
        _pegsBySupply = planningOrder.SelectMany(i => plans[i].Pegs)
            .GroupBy(p => p.SupplyId, StringComparer.Ordinal)
            .ToDictionary(g => g.Key, g => g.ToList(), StringComparer.Ordinal);
    }

    public PlanningSettings Settings { get; }

    public RunMode Mode { get; }

    public string BomFingerprint { get; }

    public IReadOnlyDictionary<string, ItemPlan> Plans { get; }

    public IReadOnlyList<PlannedOrder> PlannedOrders { get; }

    public IReadOnlyList<ActionMessage> Messages { get; }

    /// <summary>How many item plans were computed (the rest were reused by a net-change run).</summary>
    public int ItemsReplanned { get; }

    public decimal PlannedValue => PlannedOrders.Sum(o => o.Value);

    public IReadOnlyList<Peg> PegsFor(string supplyId) =>
        _pegsBySupply.TryGetValue(supplyId, out var pegs) ? pegs : [];

    /// <summary>
    /// Follows a supply up the product structure to the customer orders and forecasts it ultimately
    /// serves. Each chain lists supply ids from the one asked about to the top.
    /// </summary>
    public IReadOnlyList<PegChain> Trace(string supplyId, int maxDepth = 32)
    {
        var chains = new List<PegChain>();
        Walk(supplyId, [supplyId], 0);
        return chains;

        void Walk(string supply, List<string> path, int depth)
        {
            if (depth > maxDepth)
            {
                throw new DomainException("Pegging trace exceeded its depth limit.");
            }

            foreach (var peg in PegsFor(supply))
            {
                if (peg.Requirement.Source == RequirementSource.ParentPlannedOrder)
                {
                    Walk(peg.Requirement.SourceId, [.. path, peg.Requirement.SourceId], depth + 1);
                }
                else
                {
                    chains.Add(new PegChain(path, peg.Requirement.Source, peg.Requirement.SourceId, peg.Quantity));
                }
            }
        }
    }
}

/// <summary>One route from a supply up to independent demand. <c>Quantity</c> is pegged at the last link.</summary>
public sealed record PegChain(IReadOnlyList<string> Supplies, RequirementSource EndSource, string EndDemandId, decimal Quantity);
