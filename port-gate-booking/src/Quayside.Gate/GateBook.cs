using System.Security.Cryptography;
using System.Text.Json;
using Quayside.Raft;

namespace Quayside.Gate;

/// <summary>What goes into a snapshot. Sorted, so that equal books give equal bytes.</summary>
public sealed record GateState(
    GateRules Rules,
    DateTimeOffset Clock,
    long LastId,
    SortedDictionary<DateTimeOffset, int> Capacity,
    SortedDictionary<long, Booking> Bookings,
    SortedDictionary<string, Remembered>? Keys);

/// <summary>An answer already given, kept so that a repeated request gets it again.</summary>
public sealed record Remembered(DateTimeOffset At, string Fingerprint, GateResult Result);

/// <summary>
/// Every rule about lorries and slots. It never looks at a clock, a random number or a settings file:
/// the same commands give the same book on every server.
/// </summary>
public sealed class GateBook : IStateMachine
{
    private static readonly TimeSpan SlotLength = TimeSpan.FromHours(1);
    private static readonly TimeSpan KeepKeysFor = TimeSpan.FromHours(24);

    private readonly PlantedBug _bug;
    private readonly Dictionary<string, long> _liveByContainer = [];
    private readonly Dictionary<DateTimeOffset, HashSet<long>> _bySlot = [];
    private GateState _state = Empty();

    public GateBook()
        : this(PlantedBug.None)
    {
    }

    internal GateBook(PlantedBug bug) => _bug = bug;

    public GateRules Rules => _state.Rules;

    public IEnumerable<Booking> Bookings => _state.Bookings.Values;

    public Booking? Find(long id) => _state.Bookings.GetValueOrDefault(id);

    public SlotView? Slot(DateTimeOffset start) =>
        _state.Capacity.TryGetValue(start, out int lorries) ? new SlotView(start, lorries, Taken(start)) : null;

    public IEnumerable<SlotView> Slots(DateTimeOffset from, DateTimeOffset to) =>
        _state.Capacity.Where(s => s.Key >= from && s.Key < to).Select(s => new SlotView(s.Key, s.Value, Taken(s.Key)));

    /// <summary>A short code for the whole book. Two servers with the same code hold the same data.</summary>
    public string Digest() => Convert.ToHexStringLower(SHA256.HashData(Save()))[..16];

    public byte[] Apply(byte[] command) =>
        JsonSerializer.SerializeToUtf8Bytes(
            Apply(JsonSerializer.Deserialize(command, GateJson.Default.GateCommand)!), GateJson.Default.GateResult);

    public GateResult Apply(GateCommand command)
    {
        ArgumentNullException.ThrowIfNull(command);

        // A new leader's clock may be behind the old one's. Time in the book only moves forward.
        DateTimeOffset now = command.At > _state.Clock ? command.At : _state.Clock;
        _state = _state with { Clock = now };
        return command switch
        {
            SetRules c => ChangeRules(c),
            SetCapacity c => ChangeCapacity(c),
            Arrive c => CheckIn(c, now),
            CloseDay => Close(now),
            HaulierCommand c => Once(c, now),
            _ => new GateResult(Outcome.BadRequest),
        };
    }

    public byte[] Save()
    {
        GateState state = _bug == PlantedBug.SnapshotLosesRequestKeys ? _state with { Keys = null } : _state;
        return JsonSerializer.SerializeToUtf8Bytes(state, GateJson.Default.GateState);
    }

    public void Load(byte[] state)
    {
        _state = JsonSerializer.Deserialize(state, GateJson.Default.GateState)!;
        _state = _state with { Keys = _state.Keys is null ? NewKeys() : new(_state.Keys, StringComparer.Ordinal) };
        _liveByContainer.Clear();
        _bySlot.Clear();
        foreach (Booking booking in _state.Bookings.Values)
        {
            Index(booking);
        }
    }

    private static GateState Empty() => new(new GateRules(), DateTimeOffset.MinValue, 0, [], [], NewKeys());

    // Culture-aware ordering could differ between servers.
    private static SortedDictionary<string, Remembered> NewKeys() => new(StringComparer.Ordinal);

    private GateResult Once(HaulierCommand command, DateTimeOffset now)
    {
        if (_bug == PlantedBug.IgnoresRepeatedRequests)
        {
            return Handle(command, now);
        }

        string name = $"{command.Haulier}/{command.Key}";
        string fingerprint = Fingerprint(command);
        if (_state.Keys!.TryGetValue(name, out Remembered? seen) && now - seen.At < KeepKeysFor)
        {
            return seen.Fingerprint == fingerprint ? seen.Result : new GateResult(Outcome.KeyReused);
        }

        GateResult result = Handle(command, now);
        _state.Keys[name] = new Remembered(now, fingerprint, result);
        return result;
    }

    /// <summary>The request without its time, so that a retry a minute later still counts as the same one.</summary>
    private static string Fingerprint(HaulierCommand command) =>
        Convert.ToHexStringLower(SHA256.HashData(GateJson.Encode(command with { At = default })))[..16];

    private GateResult Handle(HaulierCommand command, DateTimeOffset now) => command switch
    {
        Book c => Handle(c, now),
        Move c => Handle(c, now),
        Cancel c => Handle(c, now),
        _ => new GateResult(Outcome.BadRequest),
    };

    private GateResult Handle(Book c, DateTimeOffset now)
    {
        if (string.IsNullOrWhiteSpace(c.Vehicle) || c.Vehicle.Length > 10)
        {
            return new GateResult(Outcome.BadRequest);
        }

        if (!ContainerNumber.IsValid(c.Container))
        {
            return new GateResult(Outcome.BadContainerNumber);
        }

        if (_liveByContainer.TryGetValue(c.Container, out long other))
        {
            // Another haulier's booking is none of their business, so only say that there is one.
            Booking live = _state.Bookings[other];
            return new GateResult(Outcome.ContainerAlreadyBooked, live.Haulier == c.Haulier ? live : null);
        }

        if (Refusal(c.Haulier, c.Slot, now) is { } refusal)
        {
            return new GateResult(refusal);
        }

        _state = _state with { LastId = _state.LastId + 1 };
        return Put(new Booking(_state.LastId, c.Haulier, c.Container, c.Vehicle, c.Slot, BookingStatus.Booked, 0));
    }

    /// <summary>Takes the new place or keeps the old one. There is no moment with neither.</summary>
    private GateResult Handle(Move c, DateTimeOffset now)
    {
        if (Own(c.Haulier, c.BookingId, out Booking booking) is { } problem)
        {
            return problem;
        }

        if (booking.Slot == c.Slot)
        {
            return new GateResult(Outcome.Ok, booking);
        }

        if (now >= booking.Slot)
        {
            return new GateResult(Outcome.SlotStarted, booking);
        }

        return Refusal(c.Haulier, c.Slot, now) is { } refusal
            ? new GateResult(refusal, booking)
            : Put(booking with { Slot = c.Slot });
    }

    private GateResult Handle(Cancel c, DateTimeOffset now)
    {
        if (Own(c.Haulier, c.BookingId, out Booking booking) is { } problem)
        {
            return problem;
        }

        if (now >= booking.Slot)
        {
            return new GateResult(Outcome.SlotStarted, booking);
        }

        bool late = now > booking.Slot - TimeSpan.FromHours(Rules.FreeCancellationHours);
        return Put(booking with
        {
            Status = BookingStatus.Cancelled,
            FeePence = booking.FeePence + (late ? Rules.LateCancellationPence : 0),
        });
    }

    private GateResult CheckIn(Arrive c, DateTimeOffset now)
    {
        if (Find(c.BookingId) is not { } booking)
        {
            return new GateResult(Outcome.NoSuchBooking);
        }

        if (booking.Status == BookingStatus.Arrived)
        {
            return new GateResult(Outcome.Ok, booking); // The barrier camera often reads a plate twice.
        }

        if (booking.Status != BookingStatus.Booked)
        {
            return new GateResult(Outcome.BookingClosed, booking);
        }

        var grace = TimeSpan.FromMinutes(Rules.GraceMinutes);
        if (now < booking.Slot - grace)
        {
            return new GateResult(Outcome.TooEarly, booking);
        }

        return now > booking.Slot + SlotLength + grace
            ? new GateResult(Outcome.TooLate, booking)
            : Put(booking with { Status = BookingStatus.Arrived });
    }

    private GateResult ChangeRules(SetRules c)
    {
        GateRules r = c.Rules;
        bool sensible = r.LargestSharePercent is > 0 and <= 100 && r.GraceMinutes is >= 0 and <= 120 && r.KeepDays is >= 1 and <= 90
            && r.FreeCancellationHours >= 0 && r.LateCancellationPence >= 0 && r.MissedPence >= 0;
        if (!sensible)
        {
            return new GateResult(Outcome.BadRequest);
        }

        _state = _state with { Rules = r };
        return new GateResult(Outcome.Ok);
    }

    /// <summary>Capacity may drop below what is booked, for example when a crane fails. Nobody is thrown out.</summary>
    private GateResult ChangeCapacity(SetCapacity c)
    {
        if (c.Lorries is < 0 or > 1_000 || c.Slot.Offset != TimeSpan.Zero || c.Slot.UtcTicks % SlotLength.Ticks != 0)
        {
            return new GateResult(Outcome.BadRequest);
        }

        _state.Capacity[c.Slot] = c.Lorries;
        return new GateResult(Outcome.Ok);
    }

    private GateResult Close(DateTimeOffset now)
    {
        DateTimeOffset missedBefore = now - SlotLength - TimeSpan.FromMinutes(Rules.GraceMinutes);
        DateTimeOffset forgetBefore = now - TimeSpan.FromDays(Rules.KeepDays);
        foreach (Booking booking in _state.Bookings.Values.ToList())
        {
            if (booking.Status == BookingStatus.Booked && booking.Slot < missedBefore)
            {
                Put(booking with { Status = BookingStatus.Missed, FeePence = booking.FeePence + Rules.MissedPence });
            }
            else if (booking.Slot < forgetBefore)
            {
                _state.Bookings.Remove(booking.Id);
            }
        }

        foreach (DateTimeOffset slot in _state.Capacity.Keys.TakeWhile(s => s < forgetBefore).ToList())
        {
            _state.Capacity.Remove(slot);
            _bySlot.Remove(slot);
        }

        foreach (string key in _state.Keys!.Where(k => now - k.Value.At >= KeepKeysFor).Select(k => k.Key).ToList())
        {
            _state.Keys!.Remove(key);
        }

        return new GateResult(Outcome.Ok);
    }

    private Outcome? Refusal(string haulier, DateTimeOffset slot, DateTimeOffset now)
    {
        if (!_state.Capacity.TryGetValue(slot, out int lorries))
        {
            return Outcome.NoSuchSlot;
        }

        if (now >= slot)
        {
            return Outcome.SlotStarted;
        }

        if (Taken(slot) >= lorries)
        {
            return Outcome.SlotFull;
        }

        int most = Math.Max(2, lorries * Rules.LargestSharePercent / 100);
        int held = _bySlot.TryGetValue(slot, out HashSet<long>? ids) ? ids.Count(id => _state.Bookings[id].Haulier == haulier) : 0;
        return held >= most ? Outcome.ShareReached : null;
    }

    private GateResult? Own(string haulier, long id, out Booking booking)
    {
        booking = Find(id)!;
        if (booking is null || booking.Haulier != haulier)
        {
            return new GateResult(Outcome.NoSuchBooking);
        }

        return booking.Status == BookingStatus.Booked ? null : new GateResult(Outcome.BookingClosed, booking);
    }

    private int Taken(DateTimeOffset slot) => _bySlot.TryGetValue(slot, out HashSet<long>? ids) ? ids.Count : 0;

    private GateResult Put(Booking booking)
    {
        if (_state.Bookings.TryGetValue(booking.Id, out Booking? before))
        {
            _liveByContainer.Remove(before.Container);
            _bySlot.GetValueOrDefault(before.Slot)?.Remove(before.Id);
        }

        _state.Bookings[booking.Id] = booking;
        Index(booking);
        return new GateResult(Outcome.Ok, booking);
    }

    /// <summary>A lorry that has arrived still used its place. A cancelled one gives it back.</summary>
    private void Index(Booking booking)
    {
        if (booking.Status == BookingStatus.Booked)
        {
            _liveByContainer[booking.Container] = booking.Id;
        }

        if (booking.Status is BookingStatus.Booked or BookingStatus.Arrived)
        {
            if (!_bySlot.TryGetValue(booking.Slot, out HashSet<long>? ids))
            {
                _bySlot[booking.Slot] = ids = [];
            }

            ids.Add(booking.Id);
        }
    }
}
