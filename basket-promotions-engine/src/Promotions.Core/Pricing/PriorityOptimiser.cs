using Promotions.Core.Domain;

namespace Promotions.Core.Pricing;

/// <summary>
/// The simple rule this engine is measured against: work down the offers in catalogue order, use each as often as
/// possible on its best items, then add the best basket offer still open.
/// </summary>
internal static class PriorityOptimiser
{
    public static Plan Solve(PricingProblem problem)
    {
        var left = problem.Stock.ToArray();
        var chosen = new List<Bundle>();
        foreach (var group in problem.Bundles.GroupBy(b => b.Offer.Id))
        {
            foreach (var bundle in group.OrderByDescending(b => b.SavingPence))
            {
                while (bundle.Takes.All(t => left[t.Resource] >= t.Count))
                {
                    foreach (var t in bundle.Takes)
                    {
                        left[t.Resource] -= t.Count;
                    }

                    chosen.Add(bundle);
                }
            }
        }

        var saving = chosen.Sum(b => b.SavingPence);
        var basketSavings = problem.BasketOffers
            .Select(o => (Offer: o, Saving: o.SavingOn(SpendOn(o))))
            .Where(p => p.Saving > 0)
            .ToList();
        var best = basketSavings.Count == 0 ? default : basketSavings.MaxBy(p => p.Saving);
        return new Plan(chosen, best.Offer, saving + best.Saving, false, problem.SubtotalPence);

        long SpendOn(BasketOffer offer)
        {
            bool Counts(int c) => offer.Counts(problem.Units[problem.Classes[c].Units[0]]);
            var shelf = problem.Classes.Where((_, c) => Counts(c)).Sum(c => c.PricePence * c.Count);
            return shelf - chosen.SelectMany(b => b.Shares).Where(s => Counts(s.Class)).Sum(s => s.Saving);
        }
    }
}
