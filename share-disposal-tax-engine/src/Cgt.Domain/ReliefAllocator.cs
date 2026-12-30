namespace Cgt.Domain;

/// <summary>
/// Losses and the exempt amount may be set against whichever gains save the most tax. That only matters in a year with
/// more than one pair of rates, which 2024-25 is: 10/20% until 29 October 2024, then 18/24%.
/// </summary>
public static class ReliefAllocator
{
    public sealed record Bucket(RateWindow Rates, decimal Gains);

    /// <summary>
    /// Deductions go to the dearest gains first. What is left of the basic-rate band then goes where it saves most:
    /// 10p in the pound on the earlier gains against 6p on the later ones.
    /// Both steps are greedy; <c>ReliefAllocatorTests</c> checks the pair against every possible split.
    /// </summary>
    public static List<TaxSlice> Allocate(IReadOnlyList<Bucket> buckets, decimal deductions, decimal basicBand)
    {
        var left = new List<Bucket>();
        foreach (var bucket in buckets.OrderByDescending(b => b.Rates.Higher))
        {
            var used = Math.Min(deductions, bucket.Gains);
            deductions -= used;
            left.Add(bucket with { Gains = bucket.Gains - used });
        }

        var slices = new List<TaxSlice>();
        foreach (var bucket in left.OrderByDescending(b => b.Rates.Higher - b.Rates.Basic))
        {
            var atBasic = Math.Min(basicBand, bucket.Gains);
            basicBand -= atBasic;
            slices.Add(new TaxSlice(bucket.Rates.From, bucket.Rates.Basic, atBasic));
            slices.Add(new TaxSlice(bucket.Rates.From, bucket.Rates.Higher, bucket.Gains - atBasic));
        }

        return [.. slices.Where(s => s.Amount > 0).OrderBy(s => s.RatesFrom).ThenBy(s => s.Rate)];
    }
}
