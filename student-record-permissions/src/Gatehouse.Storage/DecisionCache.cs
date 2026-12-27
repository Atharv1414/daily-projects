using System.Collections.Concurrent;

namespace Gatehouse.Storage;

public readonly record struct DecisionKey(long Revision, ObjectRef Resource, string Permission, ObjectRef Subject);

/// <summary>
/// Remembers answers. The revision is part of the key, so a write needs no invalidation: the next
/// revision simply asks different questions. An answer that rests on something with an end date is
/// dropped when that date comes. Two generations bound the size without tracking every use.
/// </summary>
public sealed class DecisionCache(int capacity)
{
    private readonly int _perGeneration = Math.Max(1, capacity / 2);
    private readonly Lock _swap = new();
    private volatile ConcurrentDictionary<DecisionKey, Entry> _young = new();
    private volatile ConcurrentDictionary<DecisionKey, Entry> _old = new();
    private long _hits;
    private long _misses;
    private int _youngCount;

    public long Hits => Interlocked.Read(ref _hits);

    public long Misses => Interlocked.Read(ref _misses);

    public int Count => _young.Count + _old.Count;

    public bool? Find(DecisionKey key, DateTimeOffset moment)
    {
        var young = _young.TryGetValue(key, out var entry);
        if ((young || _old.TryGetValue(key, out entry)) && entry.From <= moment && moment < entry.Until)
        {
            Interlocked.Increment(ref _hits);
            if (!young)
            {
                Store(key, entry);
            }

            return entry.Allowed;
        }

        Interlocked.Increment(ref _misses);
        return null;
    }

    public void Remember(DecisionKey key, bool allowed, DateTimeOffset from, DateTimeOffset until) => Store(key, new Entry(allowed, from, until));

    private void Store(DecisionKey key, Entry entry)
    {
        if (_young.TryAdd(key, entry))
        {
            if (Interlocked.Increment(ref _youngCount) >= _perGeneration)
            {
                Swap();
            }
        }
        else
        {
            _young[key] = entry;
        }
    }

    private void Swap()
    {
        lock (_swap)
        {
            if (Volatile.Read(ref _youngCount) >= _perGeneration)
            {
                _old = _young;
                _young = new ConcurrentDictionary<DecisionKey, Entry>();
                Volatile.Write(ref _youngCount, 0);
            }
        }
    }

    private readonly record struct Entry(bool Allowed, DateTimeOffset From, DateTimeOffset Until);
}
