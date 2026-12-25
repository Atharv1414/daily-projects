using Promotions.Core.Domain;

namespace Promotions.Core.Pricing;

/// <summary>Lists every distinct way an offer can be used on the units in the basket.</summary>
internal sealed class BundleGenerator(IReadOnlyList<UnitClass> classes, int limitPerOffer)
{
    private readonly List<Bundle> _bundles = [];
    private readonly HashSet<string> _seen = [];
    private int _made;

    public IReadOnlyList<Bundle> Bundles => _bundles;

    public HashSet<int> TruncatedClasses { get; } = [];

    public HashSet<string> FloorBlocked { get; } = [];

    /// <param name="offer">Offer to expand.</param>
    /// <param name="pools">Classes that may fill each role, most expensive first.</param>
    /// <param name="token">Resource that limits the number of uses, or null.</param>
    public void Expand(ItemOffer offer, IReadOnlyList<IReadOnlyList<int>> pools, int? token)
    {
        _made = 0;
        _seen.Clear();
        var used = new int[classes.Count];
        switch (offer)
        {
            case MultiBuyOffer multi:
                Choose(pools[0], multi.Quantity, 0, used, () => Add(offer, used, token, Total(used) - multi.PricePence));
                break;
            case CheapestDiscountedOffer cheapest:
                Choose(pools[0], cheapest.Quantity, 0, used, () =>
                {
                    var low = Enumerable.Range(0, used.Length).Where(c => used[c] > 0).Min(c => classes[c].PricePence);
                    return Add(offer, used, token, low * cheapest.PercentOff / 100);
                });
                break;
            case BuyGetOffer buyGet:
                foreach (var reward in pools[1])
                {
                    used[reward]++;
                    var saving = classes[reward].PricePence * buyGet.PercentOff / 100;
                    var more = Choose(pools[0], buyGet.BuyQuantity, 0, used, () => Add(offer, used, token, saving));
                    used[reward]--;
                    if (!more)
                    {
                        break;
                    }
                }

                break;
            case MealDealOffer meal:
                FillSlots(pools, 0, used, () => Add(offer, used, token, Total(used) - meal.PricePence));
                break;
            case ReducedPriceOffer reduced:
                foreach (var c in pools[0])
                {
                    used[c]++;
                    var price = classes[c].PricePence;
                    var saving = reduced.PricePence is { } fixedPrice ? price - fixedPrice : price * (reduced.PercentOff ?? 0) / 100;
                    Add(offer, used, token, saving);
                    used[c]--;
                }

                break;
            default:
                throw new PromotionException($"Offer {offer.Id} has a kind this engine does not know.");
        }

        if (_made >= limitPerOffer)
        {
            TruncatedClasses.UnionWith(pools.SelectMany(p => p));
        }
    }

    private long Total(int[] used)
    {
        var sum = 0L;
        for (var c = 0; c < used.Length; c++)
        {
            sum += used[c] * classes[c].PricePence;
        }

        return sum;
    }

    /// <summary>Every multiset of the given size from the pool. Returns false when the limit stopped it.</summary>
    private bool Choose(IReadOnlyList<int> pool, int left, int from, int[] used, Func<bool> emit)
    {
        if (left == 0)
        {
            return emit();
        }

        for (var i = from; i < pool.Count; i++)
        {
            var c = pool[i];
            if (used[c] >= classes[c].Count)
            {
                continue;
            }

            used[c]++;
            var more = Choose(pool, left - 1, i, used, emit);
            used[c]--;
            if (!more)
            {
                return false;
            }
        }

        return true;
    }

    private bool FillSlots(IReadOnlyList<IReadOnlyList<int>> slots, int slot, int[] used, Func<bool> emit)
    {
        if (slot == slots.Count)
        {
            return emit();
        }

        foreach (var c in slots[slot])
        {
            if (used[c] >= classes[c].Count)
            {
                continue;
            }

            used[c]++;
            var more = FillSlots(slots, slot + 1, used, emit);
            used[c]--;
            if (!more)
            {
                return false;
            }
        }

        return true;
    }

    private bool Add(ItemOffer offer, int[] used, int? token, long saving)
    {
        if (++_made >= limitPerOffer)
        {
            return false;
        }

        if (saving <= 0)
        {
            return true;
        }

        var takes = new List<Take>(4);
        var units = new List<int>(4);
        for (var c = 0; c < used.Length; c++)
        {
            if (used[c] > 0)
            {
                takes.Add(new Take(c, used[c]));
                units.AddRange(Enumerable.Repeat(c, used[c]));
            }
        }

        var caps = units.ConvertAll(c => classes[c].RoomPence);
        if (caps.Sum() < saving)
        {
            FloorBlocked.Add(offer.Id);
            return true;
        }

        // The same items can fill the slots of a meal deal, or the two sides of a buy-get, in several ways.
        if (offer is MealDealOffer or BuyGetOffer && !_seen.Add($"{saving}:{string.Join(',', units)}"))
        {
            return true;
        }

        if (token is { } t)
        {
            takes.Add(new Take(t, 1));
        }

        var shares = PennyAllocator.Allocate(saving, units.ConvertAll(c => classes[c].PricePence), caps);
        _bundles.Add(new Bundle(offer, takes, units.Zip(shares).Select(p => (p.First, p.Second)).ToList(), saving));
        return true;
    }
}
