namespace AdDecisioning.Domain;

/// <summary>
/// A line item that passed every filter, the creatives that fit, its paced value per 30-second
/// equivalent and the shadow price charged for each impression it uses (0 when its budget is not scarce).
/// </summary>
public sealed record Candidate(LineItem Line, IReadOnlyList<Creative> Creatives, long Value, long ShadowPrice = 0);

/// <summary>Builds one ad break from eligible candidates.</summary>
public interface IPodAssembler
{
    string Name { get; }

    IReadOnlyList<(Candidate Candidate, Creative Creative)> Assemble(IReadOnlyList<Candidate> candidates, int maxSeconds, int maxSlots);
}

/// <summary>
/// Exact pod assembly. Competitive separation allows at most one ad per category, so this is a
/// multiple-choice knapsack: categories are the groups, each (line, creative) pair is an item with
/// weight = duration in 5-second units and a second budget of slots. Dynamic programming over
/// (group, seconds, slots) gives the optimum in O(items x seconds x slots).
/// The one-advertiser-per-break rule cuts across groups; when the optimum breaks it, the solver
/// branches on the clash (drop one side or the other) and keeps the better result. Clashes are rare
/// and shallow, so the branching stays tiny in practice; the depth is bounded anyway.
/// </summary>
public sealed class KnapsackPodAssembler : IPodAssembler
{
    public const int Unit = 5;
    private const int MaxBranchDepth = 6;

    public string Name => "optimal";

    public IReadOnlyList<(Candidate Candidate, Creative Creative)> Assemble(IReadOnlyList<Candidate> candidates, int maxSeconds, int maxSlots)
    {
        ArgumentNullException.ThrowIfNull(candidates);
        if (candidates.Count == 0 || maxSeconds < Unit || maxSlots <= 0)
        {
            return [];
        }

        var (best, _) = Solve(candidates, maxSeconds / Unit, maxSlots, MaxBranchDepth);
        return best;
    }

    private static (List<(Candidate, Creative)> Picks, long Value) Solve(IReadOnlyList<Candidate> candidates, int capacity, int maxSlots, int depth)
    {
        var picks = Knapsack(candidates, capacity, maxSlots);
        var value = Total(picks);
        var clash = picks
            .GroupBy(p => p.Item1.Line.Advertiser, StringComparer.Ordinal)
            .FirstOrDefault(g => g.Count() > 1);
        if (clash is null || depth == 0)
        {
            if (clash is null)
            {
                return (picks, value);
            }

            var kept = DropClashes(picks);
            return (kept, Total(kept));
        }

        // Branch: the advertiser may appear at most once, so solve once per line it owns (keeping only
        // that one). Branching over all its lines, not just the two that clashed, keeps this exact:
        // the best feasible break might use a third line of the same advertiser.
        var clashing = candidates
            .Where(c => string.Equals(c.Line.Advertiser, clash.Key, StringComparison.Ordinal))
            .Select(c => c.Line.Id)
            .ToHashSet(StringComparer.Ordinal);
        (List<(Candidate, Creative)> Picks, long Value) best = ([], long.MinValue);
        foreach (var keep in clashing)
        {
            var reduced = candidates
                .Where(c => !string.Equals(c.Line.Advertiser, clash.Key, StringComparison.Ordinal) || c.Line.Id == keep)
                .ToList();
            var attempt = Solve(reduced, capacity, maxSlots, depth - 1);
            if (attempt.Value > best.Value)
            {
                best = attempt;
            }
        }

        return best;
    }

    private static List<(Candidate, Creative)> DropClashes(List<(Candidate, Creative)> picks) =>
        picks.GroupBy(p => p.Item1.Line.Advertiser, StringComparer.Ordinal)
            .Select(g => g.MaxBy(p => PodValue.Of(p.Item1, p.Item2)))
            .ToList();

    private static long Total(List<(Candidate, Creative)> picks) => picks.Sum(p => PodValue.Of(p.Item1, p.Item2));

    private static List<(Candidate, Creative)> Knapsack(IReadOnlyList<Candidate> candidates, int capacity, int maxSlots)
    {
        var groups = candidates.GroupBy(c => c.Line.Category).Select(g => g.ToList()).ToList();
        var g = groups.Count;
        var width = (capacity + 1) * (maxSlots + 1);

        // dp[k][cap, slots] = best value using the first k groups within that capacity and slot count.
        var dp = new long[g + 1][];
        var choice = new int[g + 1][];
        dp[0] = new long[width];
        for (var k = 1; k <= g; k++)
        {
            dp[k] = new long[width];
            choice[k] = new int[width];
            var items = Items(groups[k - 1]);
            for (var cap = 0; cap <= capacity; cap++)
            {
                for (var s = 0; s <= maxSlots; s++)
                {
                    var idx = Index(cap, s, maxSlots);
                    var bestValue = dp[k - 1][idx];
                    var bestItem = -1;
                    if (s > 0)
                    {
                        for (var i = 0; i < items.Count; i++)
                        {
                            var w = items[i].Weight;
                            if (w > cap)
                            {
                                continue;
                            }

                            var v = dp[k - 1][Index(cap - w, s - 1, maxSlots)] + items[i].Value;
                            if (v > bestValue)
                            {
                                bestValue = v;
                                bestItem = i;
                            }
                        }
                    }

                    dp[k][idx] = bestValue;
                    choice[k][idx] = bestItem;
                }
            }
        }

        // Walk back from the full budget.
        var picks = new List<(Candidate, Creative)>();
        var c = capacity;
        var sl = maxSlots;
        for (var k = g; k >= 1; k--)
        {
            var item = choice[k][Index(c, sl, maxSlots)];
            if (item < 0)
            {
                continue;
            }

            var chosen = Items(groups[k - 1])[item];
            picks.Add((chosen.Candidate, chosen.Creative));
            c -= chosen.Weight;
            sl--;
        }

        return picks;
    }

    private static int Index(int cap, int slots, int maxSlots) => (cap * (maxSlots + 1)) + slots;

    private static List<(Candidate Candidate, Creative Creative, int Weight, long Value)> Items(List<Candidate> group) =>
        group.SelectMany(cand => cand.Creatives.Select(cr => (cand, cr, cr.DurationSeconds / Unit, PodValue.Of(cand, cr)))).ToList();
}

/// <summary>
/// The baseline most ad servers start with: sort by value, take each line's longest creative that
/// still fits, skip anything that clashes. Fast and simple, but it strands seconds and can let one
/// long ad block two better short ones.
/// </summary>
public sealed class GreedyPodAssembler : IPodAssembler
{
    public string Name => "greedy";

    public IReadOnlyList<(Candidate Candidate, Creative Creative)> Assemble(IReadOnlyList<Candidate> candidates, int maxSeconds, int maxSlots)
    {
        ArgumentNullException.ThrowIfNull(candidates);
        var picks = new List<(Candidate, Creative)>();
        var categories = new HashSet<AdCategory>();
        var advertisers = new HashSet<string>(StringComparer.Ordinal);
        var left = maxSeconds;
        foreach (var candidate in candidates.OrderByDescending(c => PodValue.TierWeight(c.Line.Tier) + c.Value).ThenBy(c => c.Line.Id, StringComparer.Ordinal))
        {
            if (picks.Count == maxSlots)
            {
                break;
            }

            if (categories.Contains(candidate.Line.Category) || advertisers.Contains(candidate.Line.Advertiser))
            {
                continue;
            }

            var creative = candidate.Creatives.Where(c => c.DurationSeconds <= left).MaxBy(c => c.DurationSeconds);
            if (creative is null)
            {
                continue;
            }

            picks.Add((candidate, creative));
            categories.Add(candidate.Line.Category);
            advertisers.Add(candidate.Line.Advertiser);
            left -= creative.DurationSeconds;
        }

        return picks;
    }
}
