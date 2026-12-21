using System.Numerics;

namespace Safeguarding.Domain.Matching;

/// <summary>
/// Finds which of a set of amounts add up to a target, and, more importantly, whether the answer is the only one.
/// Meet in the middle: list the sums of each half, sort them, and walk the two lists towards each other.
/// 30 candidates cost 2 x 32,768 sums instead of 2^30 combinations.
/// </summary>
public static class SubsetSum
{
    /// <param name="Mask">Bit i is set when amount i is in the first answer found. Zero when there is none.</param>
    /// <param name="Solutions">The number of non-empty subsets that hit the target, stopping at two.</param>
    public readonly record struct Answer(ulong Mask, int Solutions)
    {
        public bool Contains(int index) => (Mask & (1UL << index)) != 0;

        public int Size => BitOperations.PopCount(Mask);
    }

    public static Answer Find(ReadOnlySpan<long> amounts, long target)
    {
        ArgumentOutOfRangeException.ThrowIfGreaterThan(amounts.Length, 40);
        var half = amounts.Length / 2;
        var left = SumsOf(amounts[..half]);
        var right = SumsOf(amounts[half..]);

        ulong first = 0;
        var solutions = 0;
        var r = right.Length - 1;
        for (var l = 0; l < left.Length && solutions < 2; l++)
        {
            while (r >= 0 && left[l].Sum + right[r].Sum > target)
            {
                r--;
            }

            // Several right-hand subsets can share one sum, so look along the run without moving the main pointer.
            for (var k = r; k >= 0 && left[l].Sum + right[k].Sum == target && solutions < 2; k--)
            {
                var mask = left[l].Mask | ((ulong)right[k].Mask << half);
                if (mask == 0)
                {
                    continue; // the empty set is not an answer, even for a target of zero
                }
                solutions++;
                if (solutions == 1)
                {
                    first = mask;
                }
            }
        }
        return new Answer(first, solutions);
    }

    private static (long Sum, uint Mask)[] SumsOf(ReadOnlySpan<long> amounts)
    {
        var sums = new (long Sum, uint Mask)[1 << amounts.Length];
        for (var i = 0; i < amounts.Length; i++)
        {
            var size = 1 << i;
            for (var j = 0; j < size; j++)
            {
                sums[size + j] = (sums[j].Sum + amounts[i], sums[j].Mask | (1u << i));
            }
        }
        Array.Sort(sums);
        return sums;
    }
}
