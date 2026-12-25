using System.Numerics;

namespace Promotions.Core.Pricing;

/// <summary>
/// Finds the best set of bundles for one group of connected offers by dynamic programming over what is left in stock.
/// </summary>
/// <remarks>
/// The stock is packed into one 128-bit number, a field per resource with a spare guard bit on top. "Does this bundle
/// fit?" is then a single subtraction: a field that goes below zero borrows its own guard bit and shows up in one mask.
/// The first unused class is dealt with completely before the next one, so each state only looks at bundles whose lowest
/// class is that one.
/// </remarks>
internal sealed class ComponentSolver
{
    private readonly Dictionary<UInt128, long> _memo = [];
    private readonly List<(int Bundle, UInt128 Take, long Value)>[] _byLowestClass;
    private readonly int[] _fieldAtBit = new int[128];
    private readonly UInt128[] _fieldMask;
    private readonly UInt128 _guards;
    private readonly UInt128 _classMask;
    private readonly double[] _unitBound;
    private readonly int[] _localStock;
    private readonly long _workLimit;
    private long _work;

    public ComponentSolver(PricingProblem problem, IReadOnlyList<int> bundles, long[] values, long workLimit)
    {
        _workLimit = workLimit;
        Bundles = bundles;
        Values = values;
        var resources = bundles.SelectMany(b => problem.Bundles[b].Takes).Select(t => t.Resource).Distinct().Order().ToList();
        var local = resources.Select((r, i) => (r, i)).ToDictionary(p => p.r, p => p.i);
        var classCount = resources.Count(r => r < problem.Classes.Count);
        _byLowestClass = new List<(int, UInt128, long)>[classCount];
        for (var i = 0; i < classCount; i++)
        {
            _byLowestClass[i] = [];
        }

        _fieldMask = new UInt128[resources.Count];
        _localStock = resources.Select(r => problem.Stock[r]).ToArray();
        var shifts = new int[resources.Count];
        var bit = 0;
        for (var i = 0; i < resources.Count; i++)
        {
            var width = BitOperations.Log2((uint)_localStock[i]) + 1;
            if (bit + width + 1 > 128)
            {
                Exhausted = true;
                break;
            }

            shifts[i] = bit;
            _fieldMask[i] = ((UInt128.One << width) - 1) << bit;
            _guards |= UInt128.One << (bit + width);
            Full |= (UInt128)(uint)_localStock[i] << bit;
            if (i < classCount)
            {
                _classMask |= _fieldMask[i];
                Array.Fill(_fieldAtBit, i, bit, width);
            }

            bit += width + 1;
        }

        _unitBound = BoundPerUnit(problem, local);
        if (Exhausted || bundles.Any(b => problem.Bundles[b].Takes.Any(t => problem.TruncatedClasses.Contains(t.Resource))))
        {
            Exhausted = true;
            return;
        }

        foreach (var b in bundles)
        {
            var take = UInt128.Zero;
            foreach (var t in problem.Bundles[b].Takes)
            {
                take += (UInt128)(uint)t.Count << shifts[local[t.Resource]];
            }

            // Takes are in ascending order, so the first is the lowest class.
            if (values[b] > 0)
            {
                _byLowestClass[local[problem.Bundles[b].Takes[0].Resource]].Add((b, take, values[b]));
            }
        }
    }

    public IReadOnlyList<int> Bundles { get; }

    /// <summary>Worth of each bundle in the whole problem, already weighted for the basket offer being tried.</summary>
    public long[] Values { get; }

    public UInt128 Full { get; }

    /// <summary>True when the exact answer is out of reach and only bounds and heuristics may be used.</summary>
    public bool Exhausted { get; private set; }

    /// <summary>Best total value obtainable from a stock. Meaningless once <see cref="Exhausted"/> is set.</summary>
    public long Best(UInt128 stock)
    {
        if (Exhausted || (stock & _classMask) == UInt128.Zero)
        {
            return 0;
        }

        if (_memo.TryGetValue(stock, out var known))
        {
            return known;
        }

        var field = FirstClass(stock);
        var best = Best(stock & ~_fieldMask[field]);
        foreach (var (_, take, value) in _byLowestClass[field])
        {
            if (++_work > _workLimit)
            {
                Exhausted = true;
                return 0;
            }

            if (Fits(stock, take, out var rest))
            {
                best = Math.Max(best, value + Best(rest));
            }
        }

        _memo[stock] = best;
        return best;
    }

    /// <summary>The choices open at a stock: skip the first class, or use one bundle on it.</summary>
    public IEnumerable<(int? Bundle, UInt128 Remaining, long Value)> Moves(UInt128 stock)
    {
        if ((stock & _classMask) == UInt128.Zero)
        {
            yield break;
        }

        var field = FirstClass(stock);
        yield return (null, stock & ~_fieldMask[field], 0);
        foreach (var (bundle, take, value) in _byLowestClass[field])
        {
            if (Fits(stock, take, out var rest))
            {
                yield return (bundle, rest, value);
            }
        }
    }

    /// <summary>Bundles that achieve <see cref="Best"/> from full stock.</summary>
    public List<int> Trace()
    {
        var chosen = new List<int>();
        var stock = Full;
        while ((stock & _classMask) != UInt128.Zero)
        {
            var target = Best(stock);
            var move = Moves(stock).First(m => m.Value + Best(m.Remaining) == target);
            if (move.Bundle is { } b)
            {
                chosen.Add(b);
            }

            stock = move.Remaining;
        }

        return chosen;
    }

    /// <summary>A quick answer for when the exact one is out of reach: the better of two greedy orders.</summary>
    public List<int> Greedy(PricingProblem problem)
    {
        var byValue = Pack(Bundles.OrderByDescending(b => Values[b]));
        var byRate = Pack(Bundles.OrderByDescending(b => (double)Values[b] / Weight(problem, b)));
        return byValue.Sum(b => Values[b]) >= byRate.Sum(b => Values[b]) ? byValue : byRate;

        List<int> Pack(IEnumerable<int> order)
        {
            var left = problem.Stock.ToArray();
            var chosen = new List<int>();
            foreach (var b in order.Where(b => Values[b] > 0))
            {
                while (problem.Bundles[b].Takes.All(t => left[t.Resource] >= t.Count))
                {
                    foreach (var t in problem.Bundles[b].Takes)
                    {
                        left[t.Resource] -= t.Count;
                    }

                    chosen.Add(b);
                }
            }

            return chosen;
        }
    }

    /// <summary>
    /// No packing can beat this. Each bundle's value is spread over its units by price; a unit can never contribute more
    /// than the largest share any bundle gives it.
    /// </summary>
    public long UpperBound()
    {
        var sum = 0.0;
        for (var i = 0; i < _unitBound.Length; i++)
        {
            sum += _unitBound[i] * _localStock[i];
        }

        return (long)Math.Ceiling(sum);
    }

    private static long Weight(PricingProblem problem, int bundle) =>
        problem.Bundles[bundle].Shares.Sum(s => problem.Classes[s.Class].PricePence);

    private double[] BoundPerUnit(PricingProblem problem, Dictionary<int, int> local)
    {
        var bound = new double[_byLowestClass.Length];
        foreach (var b in Bundles)
        {
            var rate = (double)Values[b] / Weight(problem, b);
            foreach (var c in problem.Bundles[b].Shares.Select(s => s.Class).Distinct())
            {
                // A truncated pool may hide a better bundle, so assume the whole price could go.
                var price = problem.Classes[c].PricePence;
                var share = problem.TruncatedClasses.Contains(c) ? 100.0 * price : rate * price;
                bound[local[c]] = Math.Max(bound[local[c]], share);
            }
        }

        return bound;
    }

    private int FirstClass(UInt128 stock) => _fieldAtBit[(int)UInt128.TrailingZeroCount(stock & _classMask)];

    private bool Fits(UInt128 stock, UInt128 take, out UInt128 rest)
    {
        var difference = (stock | _guards) - take;
        rest = difference & ~_guards;
        return (difference & _guards) == _guards;
    }
}
