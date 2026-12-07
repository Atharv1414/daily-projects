namespace SmartCharging.Domain;

/// <summary>Turns a planning problem into per-slot energy for every session.</summary>
public interface IChargingStrategy
{
    string Name { get; }

    Schedule Plan(PlanningProblem problem);
}

public static class StrategyCatalogue
{
    public static readonly IReadOnlyList<IChargingStrategy> All =
    [
        new UncontrolledStrategy(),
        new EqualShareStrategy(),
        new LeastLaxityStrategy(),
        new OptimalFlowStrategy(),
    ];

    public static IChargingStrategy Find(string name) =>
        All.FirstOrDefault(s => string.Equals(s.Name, name, StringComparison.OrdinalIgnoreCase))
        ?? throw new DomainException($"Unknown strategy '{name}'. Known: {string.Join(", ", All.Select(s => s.Name))}.");
}

/// <summary>What happens with no load management at all: every car pulls its maximum from the moment it plugs in.</summary>
public sealed class UncontrolledStrategy : IChargingStrategy
{
    public string Name => "uncontrolled";

    public Schedule Plan(PlanningProblem problem)
    {
        problem.Validate();
        var schedule = new Schedule(Name, problem);
        for (var i = 0; i < problem.Sessions.Count; i++)
        {
            var s = problem.Sessions[i];
            var remaining = s.RequiredWh;
            for (var t = s.FirstSlot; t < Math.Min(s.EndSlot, problem.SlotCount) && remaining > 0; t++)
            {
                if (t < 0)
                {
                    continue;
                }

                var give = Math.Min(s.MaxWhPerSlot, remaining);
                schedule[i, t] = give;
                remaining -= give;
            }
        }

        return schedule;
    }
}

/// <summary>
/// The usual "dynamic load management" in commercial chargers: charge as soon as possible,
/// sharing the site and feeder limits equally (water-filling) among cars that still need energy. Price-blind.
/// </summary>
public sealed class EqualShareStrategy : IChargingStrategy
{
    public string Name => "equal-share";

    public Schedule Plan(PlanningProblem problem)
    {
        problem.Validate();
        var schedule = new Schedule(Name, problem);
        var remaining = problem.Sessions.Select(s => s.RequiredWh).ToArray();
        var feederBudget = new Dictionary<string, long>(StringComparer.Ordinal);

        for (var t = 0; t < problem.SlotCount; t++)
        {
            var active = Enumerable.Range(0, problem.Sessions.Count)
                .Where(i => problem.Sessions[i].ActiveIn(t) && remaining[i] > 0)
                .ToList();
            if (active.Count == 0)
            {
                continue;
            }

            foreach (var f in problem.Site.Feeders)
            {
                feederBudget[f.Id] = Slots.KwToWh(f.CapacityKw);
            }

            var siteBudget = Slots.KwToWh(problem.SiteHeadroomKw[t]);
            var caps = active.ToDictionary(i => i, i => Math.Min(problem.Sessions[i].MaxWhPerSlot, remaining[i]));
            var given = active.ToDictionary(i => i, _ => 0L);

            // Repeat: share the site budget, clip any feeder that overflows, hand its spare back to the others.
            for (var round = 0; round <= problem.Site.Feeders.Count && siteBudget > 0; round++)
            {
                var open = active.Where(i => caps[i] > given[i] && feederBudget[problem.Sessions[i].FeederId] > 0).ToList();
                if (open.Count == 0)
                {
                    break;
                }

                var shares = WaterFill.Allocate(open.Select(i => caps[i] - given[i]).ToList(), siteBudget);
                var clipped = false;
                foreach (var group in open.Select((i, k) => (i, share: shares[k])).GroupBy(x => problem.Sessions[x.i].FeederId))
                {
                    var wanted = group.Sum(x => x.share);
                    var budget = feederBudget[group.Key];
                    var members = group.ToList();
                    var fitted = wanted <= budget
                        ? members.Select(x => x.share).ToList()
                        : WaterFill.Allocate(members.Select(x => x.share).ToList(), budget);
                    clipped |= wanted > budget;
                    for (var k = 0; k < members.Count; k++)
                    {
                        given[members[k].i] += fitted[k];
                        siteBudget -= fitted[k];
                        feederBudget[group.Key] -= fitted[k];
                    }
                }

                if (!clipped)
                {
                    break;
                }
            }

            foreach (var i in active)
            {
                schedule[i, t] = given[i];
                remaining[i] -= given[i];
            }
        }

        return schedule;
    }
}

/// <summary>
/// A fast heuristic: serve the tightest sessions first (fleet before staff before visitors, then least laxity),
/// putting each one's energy into the cheapest slots still free in its window. Floors first, then the rest.
/// </summary>
public sealed class LeastLaxityStrategy : IChargingStrategy
{
    public string Name => "least-laxity";

    public Schedule Plan(PlanningProblem problem)
    {
        problem.Validate();
        var schedule = new Schedule(Name, problem);
        var siteLeft = problem.SiteHeadroomKw.Select(Slots.KwToWh).ToArray();
        var feederLeft = problem.Site.Feeders.ToDictionary(
            f => f.Id,
            f => Enumerable.Repeat(Slots.KwToWh(f.CapacityKw), problem.SlotCount).ToArray(),
            StringComparer.Ordinal);

        var order = Enumerable.Range(0, problem.Sessions.Count)
            .OrderByDescending(i => problem.Sessions[i].Priority)
            .ThenBy(i => problem.Sessions[i].LaxitySlots)
            .ThenBy(i => problem.Sessions[i].Id, StringComparer.Ordinal)
            .ToList();

        foreach (var pass in new[] { true, false })
        {
            foreach (var i in order)
            {
                var s = problem.Sessions[i];
                var target = pass ? s.FloorWh : s.RequiredWh;
                var need = target - schedule.DeliveredWh(i);
                if (need <= 0)
                {
                    continue;
                }

                var cheapest = Enumerable.Range(Math.Max(0, s.FirstSlot), Math.Max(0, Math.Min(s.EndSlot, problem.SlotCount) - Math.Max(0, s.FirstSlot)))
                    .OrderBy(problem.EffectivePence)
                    .ThenBy(t => t);
                var feeder = feederLeft[s.FeederId];
                foreach (var t in cheapest)
                {
                    if (need <= 0)
                    {
                        break;
                    }

                    var room = Math.Min(Math.Min(s.MaxWhPerSlot - schedule[i, t], need), Math.Min(siteLeft[t], feeder[t]));
                    if (room <= 0)
                    {
                        continue;
                    }

                    schedule[i, t] += room;
                    siteLeft[t] -= room;
                    feeder[t] -= room;
                    need -= room;
                }
            }
        }

        return schedule;
    }
}

/// <summary>
/// The exact optimum of the linear programme as a min-cost flow:
/// source → session (floor and top-up arcs with priority bonuses) → (feeder, slot) → slot → sink.
/// Maximises delivered energy, serves floors before top-ups and higher priorities first, then minimises price and carbon.
/// </summary>
public sealed class OptimalFlowStrategy : IChargingStrategy
{
    /// <summary>Price scale: 1 pence/kWh = 10,000 cost units per Wh, leaving room for an earliest-slot tie-break.</summary>
    internal const long PriceScale = 10_000;

    /// <summary>Bonuses are 50 million units apart, far more than any price spread (a £50/kWh spike is 5 million).</summary>
    internal static long Bonus(Priority priority, bool floor) => (floor ? 300_000_000L : 100_000_000L) + ((long)priority * 50_000_000L);

    public string Name => "optimal";

    public int LastAugmentations { get; private set; }

    public Schedule Plan(PlanningProblem problem)
    {
        problem.Validate();
        var n = problem.Sessions.Count;
        var slots = problem.SlotCount;
        var feeders = problem.Site.Feeders;
        const int source = 0;
        const int sink = 1;
        var sessionNode = 2;
        var feederSlotNode = sessionNode + n;
        var slotNode = feederSlotNode + (feeders.Count * slots);
        var graph = new MinCostFlow(slotNode + slots);
        var feederIndex = feeders.Select((f, k) => (f.Id, k)).ToDictionary(x => x.Id, x => x.k, StringComparer.Ordinal);

        for (var t = 0; t < slots; t++)
        {
            graph.AddEdge(slotNode + t, sink, Slots.KwToWh(problem.SiteHeadroomKw[t]), 0);
            for (var f = 0; f < feeders.Count; f++)
            {
                graph.AddEdge(feederSlotNode + (f * slots) + t, slotNode + t, Slots.KwToWh(feeders[f].CapacityKw), 0);
            }
        }

        var edges = new List<(int Session, int Slot, int Edge)>();
        for (var i = 0; i < n; i++)
        {
            var s = problem.Sessions[i];
            graph.AddEdge(source, sessionNode + i, s.FloorWh, -Bonus(s.Priority, floor: true));
            graph.AddEdge(source, sessionNode + i, s.RequiredWh - s.FloorWh, -Bonus(s.Priority, floor: false));
            var f = feederIndex[s.FeederId];
            for (var t = Math.Max(0, s.FirstSlot); t < Math.Min(s.EndSlot, slots); t++)
            {
                var cost = (long)Math.Round(problem.EffectivePence(t) * PriceScale) + t;
                var e = graph.AddEdge(sessionNode + i, feederSlotNode + (f * slots) + t, s.MaxWhPerSlot, cost);
                edges.Add((i, t, e));
            }
        }

        graph.Solve(source, sink);
        LastAugmentations = graph.Augmentations;
        var schedule = new Schedule(Name, problem);
        foreach (var (i, t, e) in edges)
        {
            schedule[i, t] = graph.Flow(e);
        }

        return schedule;
    }
}

/// <summary>Max-min fair split of a budget among claimants with individual caps, in whole units.</summary>
public static class WaterFill
{
    public static List<long> Allocate(IReadOnlyList<long> caps, long budget)
    {
        var result = new List<long>(new long[caps.Count]);
        if (budget <= 0 || caps.Count == 0)
        {
            return result;
        }

        var order = Enumerable.Range(0, caps.Count).OrderBy(i => caps[i]).ThenBy(i => i).ToList();
        var left = budget;
        for (var k = 0; k < order.Count; k++)
        {
            var claimants = order.Count - k;
            var fair = left / claimants;
            var i = order[k];
            var give = Math.Min(Math.Max(0, caps[i]), fair);
            result[i] = give;
            left -= give;
        }

        // Hand out the integer remainder (fewer units than claimants) to whoever is still below their cap.
        foreach (var i in order)
        {
            if (left == 0)
            {
                break;
            }

            if (result[i] < caps[i])
            {
                var extra = Math.Min(caps[i] - result[i], left);
                result[i] += extra;
                left -= extra;
            }
        }

        return result;
    }
}
