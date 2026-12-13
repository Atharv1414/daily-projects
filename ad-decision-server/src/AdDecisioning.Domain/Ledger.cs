using System.Collections.Concurrent;

namespace AdDecisioning.Domain;

/// <summary>
/// Impression budgets with two-phase accounting. A decision reserves an impression; the player's
/// impression beacon confirms it; a reservation nobody confirms is released when it expires, because
/// players drop breaks (the viewer skips, closes the app or loses signal). A cap is never exceeded:
/// delivered + reserved is checked and incremented under the line's own lock.
/// </summary>
public sealed class BudgetLedger
{
    private readonly ConcurrentDictionary<string, Account> _accounts = new(StringComparer.Ordinal);
    private readonly ConcurrentDictionary<string, Reservation> _reservations = new(StringComparer.Ordinal);

    public void SetCap(string lineItemId, long cap) => Get(lineItemId).Cap = cap;

    /// <summary>Restores the delivered count after a restart, from the impressions table.</summary>
    public void SetDelivered(string lineItemId, long delivered)
    {
        var account = Get(lineItemId);
        lock (account)
        {
            account.Delivered = delivered;
        }
    }

    public long Committed(string lineItemId)
    {
        var account = Get(lineItemId);
        lock (account)
        {
            return account.Delivered + account.Reserved;
        }
    }

    public (long Delivered, long Reserved) Snapshot(string lineItemId)
    {
        var account = Get(lineItemId);
        lock (account)
        {
            return (account.Delivered, account.Reserved);
        }
    }

    public bool HasRoom(string lineItemId)
    {
        var account = Get(lineItemId);
        lock (account)
        {
            return account.Cap <= 0 || account.Delivered + account.Reserved < account.Cap;
        }
    }

    /// <summary>Reserves one impression. Returns false if the cap would be exceeded or the key was already used.</summary>
    public bool TryReserve(string reservationKey, string lineItemId, DateTimeOffset expiresAt)
    {
        var account = Get(lineItemId);
        lock (account)
        {
            if (account.Cap > 0 && account.Delivered + account.Reserved >= account.Cap)
            {
                return false;
            }

            if (!_reservations.TryAdd(reservationKey, new Reservation(lineItemId, expiresAt)))
            {
                return false;
            }

            account.Reserved++;
            return true;
        }
    }

    /// <summary>
    /// Turns a reservation into a delivered impression. A beacon for an expired (already released)
    /// reservation still counts: the ad really played, so it is delivered even if that runs slightly
    /// over the cap. That is reported as over-delivery rather than silently dropped.
    /// </summary>
    public ConfirmOutcome Confirm(string reservationKey, string lineItemId)
    {
        var account = Get(lineItemId);
        lock (account)
        {
            if (_reservations.TryRemove(reservationKey, out _))
            {
                account.Reserved--;
                account.Delivered++;
                return ConfirmOutcome.Confirmed;
            }

            account.Delivered++;
            return ConfirmOutcome.LateBeacon;
        }
    }

    /// <summary>Releases every reservation that expired at or before <paramref name="now"/>.</summary>
    public int ReleaseExpired(DateTimeOffset now)
    {
        var released = 0;
        foreach (var (key, reservation) in _reservations)
        {
            if (reservation.ExpiresAt > now)
            {
                continue;
            }

            var account = Get(reservation.LineItemId);
            lock (account)
            {
                if (_reservations.TryRemove(key, out _))
                {
                    account.Reserved--;
                    released++;
                }
            }
        }

        return released;
    }

    /// <summary>Releases one reservation now, e.g. when the rest of a break could not be reserved.</summary>
    public void Release(string reservationKey)
    {
        if (_reservations.TryGetValue(reservationKey, out var reservation))
        {
            var account = Get(reservation.LineItemId);
            lock (account)
            {
                if (_reservations.TryRemove(reservationKey, out _))
                {
                    account.Reserved--;
                }
            }
        }
    }

    public int OpenReservations => _reservations.Count;

    public bool IsReserved(string reservationKey) => _reservations.ContainsKey(reservationKey);

    private Account Get(string lineItemId) => _accounts.GetOrAdd(lineItemId, _ => new Account());

    private sealed class Account
    {
        public long Cap { get; set; }

        public long Delivered { get; set; }

        public long Reserved { get; set; }
    }

    private sealed record Reservation(string LineItemId, DateTimeOffset ExpiresAt);
}

public enum ConfirmOutcome
{
    Confirmed,
    LateBeacon,
}

/// <summary>
/// Per-household viewing history for frequency caps and the ad-load cap (most ad seconds a household
/// sees per rolling hour). Counted at decision time rather than at beacon time: a dropped break then
/// uses up cap it never delivered, which is the safer side to err on for viewers.
/// </summary>
public sealed class FrequencyStore(TimeSpan retention)
{
    private readonly ConcurrentDictionary<string, History> _households = new(StringComparer.Ordinal);

    public int Households => _households.Count;

    public int Count(string householdId, string lineItemId, DateTimeOffset now, TimeSpan window)
    {
        if (!_households.TryGetValue(householdId, out var history))
        {
            return 0;
        }

        var since = now - window;
        lock (history)
        {
            var n = 0;
            foreach (var e in history.Events)
            {
                if (e.At > since && e.At <= now && string.Equals(e.LineItemId, lineItemId, StringComparison.Ordinal))
                {
                    n++;
                }
            }

            return n;
        }
    }

    public int AdSecondsInLastHour(string householdId, DateTimeOffset now)
    {
        if (!_households.TryGetValue(householdId, out var history))
        {
            return 0;
        }

        var since = now - TimeSpan.FromHours(1);
        lock (history)
        {
            return history.Events.Where(e => e.At > since && e.At <= now).Sum(e => e.Seconds);
        }
    }

    public void Record(string householdId, DateTimeOffset at, IEnumerable<PlacedAd> ads)
    {
        ArgumentNullException.ThrowIfNull(ads);
        var history = _households.GetOrAdd(householdId, _ => new History());
        lock (history)
        {
            foreach (var ad in ads)
            {
                history.Events.Add(new Seen(ad.LineItemId, at, ad.DurationSeconds));
            }

            history.LastSeen = at;
            var cutoff = at - retention;
            history.Events.RemoveAll(e => e.At <= cutoff);
        }
    }

    /// <summary>Drops households with nothing inside the retention window; bounds memory over a long run.</summary>
    public int Evict(DateTimeOffset now)
    {
        var cutoff = now - retention;
        var evicted = 0;
        foreach (var (key, history) in _households)
        {
            bool stale;
            lock (history)
            {
                stale = history.LastSeen <= cutoff;
            }

            if (stale && _households.TryRemove(key, out _))
            {
                evicted++;
            }
        }

        return evicted;
    }

    private sealed class History
    {
        public List<Seen> Events { get; } = [];

        public DateTimeOffset LastSeen { get; set; }
    }

    private readonly record struct Seen(string LineItemId, DateTimeOffset At, int Seconds);
}
