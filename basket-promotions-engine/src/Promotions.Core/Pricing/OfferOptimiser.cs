using Promotions.Core.Domain;

namespace Promotions.Core.Pricing;

/// <summary>A chosen set of bundles and at most one basket offer.</summary>
internal sealed record Plan(
    IReadOnlyList<Bundle> Bundles,
    BasketOffer? BasketOffer,
    long SavingPence,
    bool Proven,
    long UpperBoundPence);

/// <summary>
/// Chooses the bundles and the basket offer together. They pull against each other: every penny an item offer saves is a
/// penny less towards "spend £40", and is itself discounted by "10% off".
/// </summary>
/// <remarks>
/// <para>
/// For a percentage offer of P% the total saving is <c>D + floor(P/100 x (E - e))</c>, where D is the item saving, e the
/// part of it on qualifying goods and E their shelf price. As D is a whole number, that is <c>floor</c> of a quantity
/// linear in D and e, so giving each bundle the value <c>100 D - P e</c> and maximising the sum is exact, rounding
/// included.
/// </para>
/// <para>
/// A minimum spend adds the constraint <c>e &lt;= E - minimum</c>. The unconstrained optimum is tried first; only if it
/// breaks the constraint is a branch and bound search run, with the unconstrained optimum of the remaining stock as its
/// bound.
/// </para>
/// </remarks>
internal sealed class OfferOptimiser(SolverLimits limits)
{
    /// <summary>Values are held in hundredths of a penny so that percentages stay whole.</summary>
    private const long Scale = 100;

    public Plan Solve(PricingProblem problem)
    {
        var components = Split(problem);
        var plans = new List<Plan> { SolveFor(problem, components, null)! };
        plans.AddRange(problem.BasketOffers.Select(o => SolveFor(problem, components, o)).OfType<Plan>());

        // First of equals, so an offer that adds nothing is not reported as used.
        var best = plans.MaxBy(p => p.SavingPence)!;
        if (plans.Exists(p => !p.Proven))
        {
            // A search cut short must still never be worse than simply working down the list.
            var simple = PriorityOptimiser.Solve(problem);
            best = simple.SavingPence > best.SavingPence ? simple : best;
        }

        return best with
        {
            Proven = plans.TrueForAll(p => p.UpperBoundPence <= best.SavingPence),
            UpperBoundPence = plans.Max(p => p.UpperBoundPence),
        };
    }

    /// <summary>Groups bundles that share any resource. Groups can be solved apart.</summary>
    private static List<List<int>> Split(PricingProblem problem)
    {
        var parent = Enumerable.Range(0, problem.Stock.Count).ToArray();
        int Find(int x) => parent[x] == x ? x : parent[x] = Find(parent[x]);
        foreach (var bundle in problem.Bundles)
        {
            foreach (var take in bundle.Takes)
            {
                parent[Find(take.Resource)] = Find(bundle.Takes[0].Resource);
            }
        }

        return Enumerable.Range(0, problem.Bundles.Count)
            .GroupBy(b => Find(problem.Bundles[b].Takes[0].Resource))
            .Select(g => g.ToList())
            .ToList();
    }

    private Plan? SolveFor(PricingProblem problem, List<List<int>> components, BasketOffer? offer)
    {
        var counts = problem.Classes.Select(c => offer?.Counts(problem.Units[c.Units[0]]) ?? false).ToArray();
        var qualifying = problem.Classes.Where((_, c) => counts[c]).Sum(c => c.PricePence * c.Count);
        var budget = qualifying - (offer?.MinimumSpendPence ?? 0);
        if (offer is not null && (budget < 0 || qualifying == 0))
        {
            return null;
        }

        var percent = offer is BasketPercentOffer p ? p.PercentOff : 0;
        var cost = problem.Bundles.Select(b => b.Shares.Where(s => counts[s.Class]).Sum(s => s.Saving)).ToArray();
        var values = problem.Bundles.Select((b, i) => (Scale * b.SavingPence) - (percent * cost[i])).ToArray();

        var solvers = components.ConvertAll(c => new ComponentSolver(problem, c, values, limits.ComponentWork));
        var chosen = new List<int>();
        var open = new List<ComponentSolver>();
        var bound = 0L;
        var exact = true;
        foreach (var solver in solvers)
        {
            var best = solver.Best(solver.Full);
            if (solver.Exhausted)
            {
                exact = false;
                bound += solver.UpperBound();
                chosen.AddRange(solver.Greedy(problem));
            }
            else
            {
                bound += best;
                open.Add(solver);
            }
        }

        var left = budget - chosen.Sum(b => cost[b]);
        var free = open.SelectMany(s => s.Trace()).ToList();
        if (offer is null || free.Sum(b => cost[b]) <= left)
        {
            chosen.AddRange(free);
        }
        else if (left < 0)
        {
            return null;
        }
        else
        {
            var search = new ConstrainedSearch(open, cost, left, limits.ConstrainedNodes);
            chosen.AddRange(search.Run());
            exact &= search.Complete;
        }

        // What the basket offer would take off if nothing else were reduced; the values already allow for the rest.
        var ceiling = (bound + (Scale * (offer is SpendAndSaveOffer s ? s.SavePence : 0)) + (percent * qualifying)) / Scale;
        var saving = chosen.Sum(b => problem.Bundles[b].SavingPence)
            + (offer?.SavingOn(qualifying - chosen.Sum(b => cost[b])) ?? 0);
        return new Plan(
            chosen.ConvertAll(b => problem.Bundles[b]),
            offer,
            saving,
            exact,
            exact ? saving : Math.Max(saving, ceiling));
    }
}
