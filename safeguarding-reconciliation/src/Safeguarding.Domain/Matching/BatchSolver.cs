namespace Safeguarding.Domain.Matching;

/// <summary>
/// Works out which card receipts make up one settlement line from the card acquirer. The line says only
/// "SETTLEMENT £1,284.16". Three searches are tried, smallest first:
/// a run of receipts between two cut-off times, a run with one receipt held back, and any combination at all.
/// </summary>
/// <remarks>
/// The searches differ in how much luck they allow. With n receipts there are about n²/2 runs but 2ⁿ combinations.
/// Among 2²⁵ combinations of ordinary amounts, dozens hit any given total by chance, so "it adds up" proves nothing.
/// <see cref="ExpectedCoincidences"/> puts a number on that and the engine refuses when it is too high.
/// </remarks>
internal static class BatchSolver
{
    internal sealed record Proposal(MatchRule Rule, IReadOnlyList<CashItem> Items, int Solutions, double Coincidences);

    /// <summary>Returns the first search that finds anything, or null when none does.</summary>
    internal static Proposal? Solve(IReadOnlyList<CashItem> receipts, long target, MatchingOptions options)
    {
        if (receipts.Count == 0)
        {
            return null;
        }

        var amounts = receipts.Select(r => r.Pence).ToArray();
        return Window(receipts, amounts, target)
            ?? WindowLessOne(receipts, amounts, target)
            ?? AnySubset(receipts, amounts, target, options);
    }

    private static Proposal? Window(IReadOnlyList<CashItem> receipts, long[] amounts, long target)
    {
        List<CashItem>? found = null;
        var solutions = 0;
        for (var start = 0; start < amounts.Length; start++)
        {
            long sum = 0;
            for (var end = start; end < amounts.Length && sum < target; end++)
            {
                sum += amounts[end];
                if (sum == target)
                {
                    solutions++;
                    found ??= [.. receipts.Skip(start).Take(end - start + 1)];
                }
            }
        }
        double n = amounts.Length;
        return found is null
            ? null
            : new Proposal(MatchRule.CutOffWindow, found, solutions, ExpectedCoincidences(n * (n + 1) / 2, amounts));
    }

    private static Proposal? WindowLessOne(IReadOnlyList<CashItem> receipts, long[] amounts, long target)
    {
        List<CashItem>? found = null;
        var solutions = 0;
        long tried = 0;
        for (var start = 0; start < amounts.Length; start++)
        {
            var sum = amounts[start];
            for (var end = start + 1; end < amounts.Length; end++)
            {
                sum += amounts[end];

                // Dropping the first or last receipt only gives a shorter run, which Window has already tried.
                for (var gap = start + 1; gap < end; gap++)
                {
                    tried++;
                    if (sum - amounts[gap] == target)
                    {
                        solutions++;
                        found ??= [.. receipts.Skip(start).Take(end - start + 1).Where(r => r.Id != receipts[gap].Id)];
                    }
                }
            }
        }
        return found is null
            ? null
            : new Proposal(MatchRule.CutOffWindowLessOne, found, solutions, ExpectedCoincidences(tried, amounts));
    }

    private static Proposal? AnySubset(
        IReadOnlyList<CashItem> receipts, long[] amounts, long target, MatchingOptions options)
    {
        if (amounts.Length > options.MaxSubsetCandidates)
        {
            return null;
        }
        var answer = SubsetSum.Find(amounts, target);
        return answer.Solutions == 0
            ? null
            : new Proposal(
                MatchRule.SubsetSum,
                [.. receipts.Where((_, i) => answer.Contains(i))],
                answer.Solutions,
                ExpectedCoincidences(Math.Pow(2, amounts.Length), amounts));
    }

    /// <summary>
    /// Combinations tried, divided by the number of different totals they could land on. The totals are counted in
    /// steps of the greatest common divisor: if every receipt is a multiple of £5, there are 500 times fewer places
    /// to land than the pence suggest, and luck is 500 times more likely.
    /// </summary>
    internal static double ExpectedCoincidences(double combinations, ReadOnlySpan<long> amounts)
    {
        long total = 0, step = 0;
        foreach (var amount in amounts)
        {
            total += amount;
            step = Gcd(step, amount);
        }
        return combinations * step / total;
    }

    private static long Gcd(long a, long b)
    {
        while (b != 0)
        {
            (a, b) = (b, a % b);
        }
        return a;
    }
}
