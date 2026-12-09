using System.Globalization;
using System.Security.Cryptography;
using System.Text;

namespace Mrp.Domain;

/// <summary>
/// Material requirements planning in weekly buckets.
/// <para>
/// Items are planned in low-level-code order, so by the time an item is reached every parent has
/// already released its planned orders and the item's dependent demand is complete. For each item
/// the engine nets gross requirements against stock and open orders, suggests rescheduling open
/// orders before planning new ones, lot-sizes the shortfalls, offsets them by the lead time in
/// working days, and pegs every unit of supply to the requirement it covers.
/// </para>
/// </summary>
public sealed class MrpEngine(WorkingCalendar calendar)
{
    public MrpEngine()
        : this(WorkingCalendar.Default)
    {
    }

    /// <summary>A full regenerative run: every item is replanned from scratch.</summary>
    public MrpResult Run(PlanningInputs inputs) => Run(inputs, previous: null, changedItems: null);

    /// <summary>
    /// A net-change run. Only items whose own inputs changed, and everything beneath them in the BOM,
    /// are replanned; other plans are copied from <paramref name="previous"/>. Falls back to a full
    /// run if the previous result was planned with different settings or a different BOM.
    /// </summary>
    public MrpResult Run(PlanningInputs inputs, MrpResult? previous, IReadOnlyCollection<string>? changedItems)
    {
        ArgumentNullException.ThrowIfNull(inputs);
        var settings = inputs.Settings;
        if (settings.Weeks is < 1 or > 260)
        {
            throw new DomainException("A horizon needs between 1 and 260 weekly buckets.");
        }

        var duplicate = inputs.Items.GroupBy(i => i.Code, StringComparer.Ordinal).FirstOrDefault(g => g.Count() > 1);
        if (duplicate is not null)
        {
            throw new DomainException($"Item code {duplicate.Key} appears more than once.");
        }

        var items = inputs.Items.ToDictionary(i => i.Code, StringComparer.Ordinal);

        var graph = new BomGraph(items.Keys, inputs.Bom);
        var fingerprint = Fingerprint(inputs.Bom, items.Values);

        HashSet<string>? dirty = null;
        var mode = RunMode.Regenerative;
        if (previous is not null && changedItems is not null && previous.Settings == settings && previous.BomFingerprint == fingerprint)
        {
            mode = RunMode.NetChange;
            dirty = new HashSet<string>(StringComparer.Ordinal);
            foreach (var changed in changedItems.Where(items.ContainsKey))
            {
                dirty.UnionWith(graph.Descendants(changed));
            }
        }

        var demandsByItem = inputs.Demands.ToLookup(d => d.Item, StringComparer.Ordinal);
        var receiptsByItem = inputs.Receipts.ToLookup(r => r.Item, StringComparer.Ordinal);
        foreach (var d in inputs.Demands.Where(d => !items.ContainsKey(d.Item)))
        {
            throw new DomainException($"Demand {d.Id} is for unknown item {d.Item}.");
        }

        var plans = new Dictionary<string, ItemPlan>(StringComparer.Ordinal);
        var replanned = 0;
        foreach (var code in graph.PlanningOrder)
        {
            if (dirty is not null && !dirty.Contains(code) && previous!.Plans.TryGetValue(code, out var kept))
            {
                plans[code] = kept;
                continue;
            }

            var requirements = new List<Requirement>();
            requirements.AddRange(IndependentRequirements(code, demandsByItem[code], settings, out var beyond));
            foreach (var line in graph.ParentsOf(code))
            {
                foreach (var order in plans[line.Parent].PlannedOrders)
                {
                    if (line.IsEffectiveOn(order.ReleaseDate))
                    {
                        requirements.Add(new Requirement(code, order.ReleaseBucket, line.Extend(order.Quantity), RequirementSource.ParentPlannedOrder, order.Id));
                    }
                }
            }

            plans[code] = PlanItem(items[code], graph.LowLevelCode(code), requirements, receiptsByItem[code], settings, beyond);
            replanned++;
        }

        return new MrpResult(settings, mode, fingerprint, plans, graph.PlanningOrder, replanned);
    }

    /// <summary>
    /// Customer orders plus forecast. With forecast consumption, each bucket's demand is the greater
    /// of the two: orders "consume" the forecast rather than adding to it.
    /// </summary>
    internal static List<Requirement> IndependentRequirements(string item, IEnumerable<Demand> demands, PlanningSettings settings, out List<Demand> beyondHorizon)
    {
        beyondHorizon = [];
        var result = new List<Requirement>();
        var inHorizon = new List<Demand>();
        foreach (var d in demands)
        {
            if (d.Quantity <= 0)
            {
                throw new DomainException($"Demand {d.Id} must have a positive quantity.");
            }

            if (settings.IsBeyondHorizon(d.Due))
            {
                beyondHorizon.Add(d);
            }
            else
            {
                inHorizon.Add(d);
            }
        }

        foreach (var bucket in inHorizon.GroupBy(d => settings.BucketOf(d.Due)).OrderBy(g => g.Key))
        {
            var orders = bucket.Where(d => d.Kind == DemandKind.SalesOrder).OrderBy(d => d.Due).ThenBy(d => d.Id, StringComparer.Ordinal).ToList();
            var forecasts = bucket.Where(d => d.Kind == DemandKind.Forecast).OrderBy(d => d.Id, StringComparer.Ordinal).ToList();
            result.AddRange(orders.Select(o => new Requirement(item, bucket.Key, o.Quantity, RequirementSource.SalesOrder, o.Id)));
            var ordered = orders.Sum(o => o.Quantity);
            if (settings.ForecastConsumption)
            {
                var remaining = Math.Max(0, forecasts.Sum(f => f.Quantity) - ordered);
                foreach (var f in forecasts)
                {
                    if (remaining <= 0)
                    {
                        break;
                    }

                    var take = Math.Min(f.Quantity, remaining);
                    result.Add(new Requirement(item, bucket.Key, take, RequirementSource.Forecast, f.Id));
                    remaining -= take;
                }
            }
            else
            {
                result.AddRange(forecasts.Select(f => new Requirement(item, bucket.Key, f.Quantity, RequirementSource.Forecast, f.Id)));
            }
        }

        return result;
    }

    internal ItemPlan PlanItem(Item item, int lowLevelCode, List<Requirement> requirements, IEnumerable<ScheduledReceipt> receipts, PlanningSettings settings, IReadOnlyList<Demand> beyondHorizon)
    {
        var weeks = settings.Weeks;
        var gross = new decimal[weeks];
        foreach (var r in requirements)
        {
            gross[r.Bucket] += r.Quantity;
        }

        var messages = new List<ActionMessage>();
        foreach (var d in beyondHorizon)
        {
            messages.Add(new ActionMessage(ExceptionKind.DemandBeyondHorizon, item.Code, d.Id, d.Quantity, d.Due, null, "Demand falls after the planning horizon and is not planned yet."));
        }

        // Open orders inside the horizon, in due-date order. Each can be placed once, in the bucket that first needs it.
        var open = new List<(ScheduledReceipt Receipt, int Original)>();
        foreach (var r in receipts.OrderBy(r => r.Due).ThenBy(r => r.Id, StringComparer.Ordinal))
        {
            if (r.Quantity <= 0)
            {
                throw new DomainException($"Scheduled receipt {r.Id} must have a positive quantity.");
            }

            if (settings.IsBeyondHorizon(r.Due))
            {
                continue;
            }

            if (r.Due < settings.Start)
            {
                messages.Add(new ActionMessage(ExceptionKind.ReceiptPastDue, item.Code, r.Id, r.Quantity, r.Due, null, "Open order is past its due date: chase the supplier or the shop floor."));
            }

            open.Add((r, settings.BucketOf(r.Due)));
        }

        var placed = new int?[open.Count];
        var srByBucket = new decimal[weeks];
        var pab = new decimal[weeks];
        var net = new decimal[weeks];
        var plannedReceipts = new decimal[weeks];
        var plannedReleases = new decimal[weeks];
        var orders = new List<PlannedOrder>();
        var annualDemand = gross.Sum() * 52m / weeks;
        var futureOpen = new decimal[weeks];
        foreach (var (receipt, original) in open)
        {
            futureOpen[original] += receipt.Quantity;
        }

        var balance = item.Available;
        for (var b = 0; b < weeks; b++)
        {
            balance -= gross[b];

            // 1. Prefer moving an existing order to buying more: take open orders in due-date order,
            //    as long as they are due no later than the reschedule-in window allows.
            for (var i = 0; i < open.Count && balance < item.SafetyStock; i++)
            {
                if (placed[i] is not null || open[i].Original > b + settings.RescheduleInWeeks)
                {
                    continue;
                }

                placed[i] = b;
                balance += open[i].Receipt.Quantity;
                srByBucket[b] += open[i].Receipt.Quantity;
                AddRescheduleMessage(item, open[i].Receipt, open[i].Original, b, settings, messages);
            }

            // 2. Anything still short becomes a planned order, lot-sized and offset by lead time.
            if (balance < item.SafetyStock)
            {
                var shortfall = item.SafetyStock - balance;
                var lookAhead = new List<decimal>(weeks - b - 1);
                for (var k = b + 1; k < weeks; k++)
                {
                    lookAhead.Add(Math.Max(0, gross[k] - futureOpen[k]));
                }

                var quantity = item.Lot.Size(shortfall, new LotContext(lookAhead, annualDemand, item.UnitCost));
                net[b] = shortfall;
                plannedReceipts[b] = quantity;
                balance += quantity;

                var receiptDate = calendar.FirstWorkingDayFrom(settings.BucketStart(b));
                var releaseDate = calendar.SubtractWorkingDays(receiptDate, item.LeadTimeDays);
                var pastDue = releaseDate < settings.Start;
                var releaseBucket = settings.BucketOf(releaseDate);
                plannedReleases[releaseBucket] += quantity;
                var order = new PlannedOrder(
                    $"PL-{item.Code}-{b.ToString("D2", CultureInfo.InvariantCulture)}",
                    item.Code,
                    item.Sourcing,
                    quantity,
                    b,
                    receiptDate,
                    releaseDate,
                    releaseBucket,
                    pastDue,
                    decimal.Round(quantity * item.UnitCost, 2));
                orders.Add(order);
                if (pastDue)
                {
                    messages.Add(new ActionMessage(
                        ExceptionKind.ReleasePastDue,
                        item.Code,
                        order.Id,
                        quantity,
                        releaseDate,
                        settings.Start,
                        $"Should have been released on {releaseDate:yyyy-MM-dd}: release now and expedite, or accept a late receipt."));
                }
            }

            pab[b] = balance;
        }

        var placements = new List<ReceiptPlacement>(open.Count);
        for (var i = 0; i < open.Count; i++)
        {
            placements.Add(new ReceiptPlacement(open[i].Receipt, open[i].Original, placed[i]));
            if (placed[i] is null)
            {
                messages.Add(new ActionMessage(ExceptionKind.Cancel, item.Code, open[i].Receipt.Id, open[i].Receipt.Quantity, open[i].Receipt.Due, null, "Not needed inside the horizon: cancel, or push beyond the horizon."));
            }
        }

        var pegs = PegSupply(item, requirements, placements, orders);
        return new ItemPlan(item.Code, lowLevelCode, item.Available, item.SafetyStock, gross, srByBucket, pab, net, plannedReceipts, plannedReleases, requirements, placements, orders, messages, pegs);
    }

    private void AddRescheduleMessage(Item item, ScheduledReceipt receipt, int original, int target, PlanningSettings settings, List<ActionMessage> messages)
    {
        var suggested = calendar.FirstWorkingDayFrom(settings.BucketStart(target));
        if (target < original)
        {
            messages.Add(new ActionMessage(ExceptionKind.RescheduleIn, item.Code, receipt.Id, receipt.Quantity, receipt.Due, suggested, $"Needed {original - target} week(s) earlier: expedite."));
        }
        else if (target - original > settings.RescheduleOutDampingWeeks)
        {
            messages.Add(new ActionMessage(ExceptionKind.RescheduleOut, item.Code, receipt.Id, receipt.Quantity, receipt.Due, suggested, $"Not needed for {target - original} week(s): push out to free cash and capacity."));
        }
    }

    /// <summary>
    /// First-in, first-out pegging: stock covers the earliest requirements, then open orders in the
    /// bucket the plan put them, then planned orders. Supply left over is safety stock or lot excess.
    /// </summary>
    internal static List<Peg> PegSupply(Item item, List<Requirement> requirements, List<ReceiptPlacement> receipts, List<PlannedOrder> orders)
    {
        var supplies = new List<(string Id, int Bucket, decimal Quantity)>();
        if (item.Available > 0)
        {
            supplies.Add(($"STOCK-{item.Code}", -1, item.Available));
        }

        supplies.AddRange(receipts.Where(r => r.PlannedBucket is not null).Select(r => (r.Receipt.Id, r.PlannedBucket!.Value, r.Receipt.Quantity)));
        supplies.AddRange(orders.Select(o => (o.Id, o.ReceiptBucket, o.Quantity)));
        supplies.Sort((a, b) => a.Bucket != b.Bucket ? a.Bucket.CompareTo(b.Bucket) : string.CompareOrdinal(a.Id, b.Id));

        var pegs = new List<Peg>();
        var queue = requirements.OrderBy(r => r.Bucket).ThenBy(r => r.Source).ThenBy(r => r.SourceId, StringComparer.Ordinal).ToList();
        var s = 0;
        var left = supplies.Count > 0 ? supplies[0].Quantity : 0;
        foreach (var requirement in queue)
        {
            var need = requirement.Quantity;
            while (need > 0 && s < supplies.Count)
            {
                var take = Math.Min(need, left);
                if (take > 0)
                {
                    pegs.Add(new Peg(supplies[s].Id, item.Code, requirement, take));
                    need -= take;
                    left -= take;
                }

                if (left <= 0)
                {
                    s++;
                    left = s < supplies.Count ? supplies[s].Quantity : 0;
                }
            }
        }

        return pegs;
    }

    /// <summary>Hash of the inputs a net-change run assumes did not change: the BOM and item masters' planning parameters.</summary>
    internal static string Fingerprint(IEnumerable<BomLine> bom, IEnumerable<Item> items)
    {
        var sb = new StringBuilder();
        foreach (var l in bom.OrderBy(l => l.Parent, StringComparer.Ordinal).ThenBy(l => l.Component, StringComparer.Ordinal).ThenBy(l => l.EffectiveFrom))
        {
            sb.Append(CultureInfo.InvariantCulture, $"{l.Parent}>{l.Component}:{l.QuantityPer}:{l.ScrapRate}:{l.EffectiveFrom}:{l.EffectiveTo}|");
        }

        foreach (var i in items.OrderBy(i => i.Code, StringComparer.Ordinal))
        {
            sb.Append(CultureInfo.InvariantCulture, $"{i.Code}:{i.LeadTimeDays}:{i.SafetyStock}:{i.UnitCost}:{i.Lot.Format()}:{i.Sourcing}|");
        }

        return Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(sb.ToString())))[..16];
    }
}
