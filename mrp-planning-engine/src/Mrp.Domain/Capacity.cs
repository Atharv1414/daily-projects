namespace Mrp.Domain;

/// <summary>Load against capacity at one work centre in one week.</summary>
public sealed record CapacityRow(string WorkCentre, int Bucket, DateOnly WeekStart, decimal LoadHours, decimal AvailableHours)
{
    public decimal Utilisation => AvailableHours == 0 ? (LoadHours == 0 ? 0 : decimal.MaxValue) : decimal.Round(LoadHours / AvailableHours, 3);

    public bool Overloaded => LoadHours > AvailableHours;
}

/// <summary>
/// Capacity requirements planning, rough-cut: each planned works order loads its routing's setup and
/// run hours onto the week it is released. MRP itself assumes infinite capacity, so this is the check
/// that tells the planner which weeks are fantasy.
/// </summary>
public sealed class RoughCutCapacity(WorkingCalendar calendar)
{
    public IReadOnlyList<CapacityRow> Compute(MrpResult result, IReadOnlyList<WorkCentre> workCentres, IReadOnlyList<Operation> routings)
    {
        ArgumentNullException.ThrowIfNull(result);
        ArgumentNullException.ThrowIfNull(workCentres);
        ArgumentNullException.ThrowIfNull(routings);
        var settings = result.Settings;
        var centres = workCentres.ToDictionary(w => w.Code, StringComparer.Ordinal);
        var load = new Dictionary<(string, int), decimal>();
        var opsByItem = routings.ToLookup(o => o.Item, StringComparer.Ordinal);
        foreach (var op in routings.Where(op => !centres.ContainsKey(op.WorkCentre)))
        {
            throw new DomainException($"Routing for {op.Item} uses unknown work centre {op.WorkCentre}.");
        }

        foreach (var order in result.PlannedOrders.Where(o => o.Sourcing == Sourcing.Make))
        {
            foreach (var op in opsByItem[order.Item])
            {
                var key = (op.WorkCentre, order.ReleaseBucket);
                load[key] = load.GetValueOrDefault(key) + op.SetupHours + (op.RunHoursPerUnit * order.Quantity);
            }
        }

        var rows = new List<CapacityRow>(centres.Count * settings.Weeks);
        foreach (var wc in centres.Values.OrderBy(w => w.Code, StringComparer.Ordinal))
        {
            for (var b = 0; b < settings.Weeks; b++)
            {
                var start = settings.BucketStart(b);
                var days = calendar.WorkingDaysBetween(start, start.AddDays(7));
                var available = decimal.Round(days * wc.HoursPerDay * wc.Efficiency, 1);
                rows.Add(new CapacityRow(wc.Code, b, start, decimal.Round(load.GetValueOrDefault((wc.Code, b)), 1), available));
            }
        }

        return rows;
    }
}
