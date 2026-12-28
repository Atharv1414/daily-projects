using System.Text.Json;
using System.Text.Json.Serialization;

namespace Quayside.Gate;

/// <summary>
/// A change to the gate book. <see cref="At"/> is stamped once, by the server that took the request,
/// because every copy must reach the same decision and their clocks differ.
/// </summary>
[JsonPolymorphic(TypeDiscriminatorPropertyName = "do")]
[JsonDerivedType(typeof(SetRules), "rules")]
[JsonDerivedType(typeof(SetCapacity), "capacity")]
[JsonDerivedType(typeof(Book), "book")]
[JsonDerivedType(typeof(Move), "move")]
[JsonDerivedType(typeof(Cancel), "cancel")]
[JsonDerivedType(typeof(Arrive), "arrive")]
[JsonDerivedType(typeof(CloseDay), "close")]
public abstract record GateCommand(DateTimeOffset At);

/// <summary>A command from a haulier, with a key that makes repeating it harmless.</summary>
public abstract record HaulierCommand(DateTimeOffset At, string Haulier, string Key) : GateCommand(At);

public sealed record SetRules(DateTimeOffset At, GateRules Rules) : GateCommand(At);

public sealed record SetCapacity(DateTimeOffset At, DateTimeOffset Slot, int Lorries) : GateCommand(At);

public sealed record Book(
    DateTimeOffset At, string Haulier, string Key, string Container, string Vehicle, DateTimeOffset Slot)
    : HaulierCommand(At, Haulier, Key);

public sealed record Move(DateTimeOffset At, string Haulier, string Key, long BookingId, DateTimeOffset Slot)
    : HaulierCommand(At, Haulier, Key);

public sealed record Cancel(DateTimeOffset At, string Haulier, string Key, long BookingId) : HaulierCommand(At, Haulier, Key);

public sealed record Arrive(DateTimeOffset At, long BookingId) : GateCommand(At);

/// <summary>Marks missed bookings and clears out old ones.</summary>
public sealed record CloseDay(DateTimeOffset At) : GateCommand(At);

/// <summary>
/// The terminal's rules. They travel through the log like everything else: if each server read them
/// from its own settings file, one wrong file would make the copies disagree for good.
/// </summary>
public sealed record GateRules
{
    /// <summary>The most of one slot that a single haulier may hold, in percent, but never less than two lorries.</summary>
    public int LargestSharePercent { get; init; } = 40;

    public int GraceMinutes { get; init; } = 30;

    public int FreeCancellationHours { get; init; } = 4;

    public int LateCancellationPence { get; init; } = 1_500;

    public int MissedPence { get; init; } = 4_000;

    public int KeepDays { get; init; } = 14;
}

public enum BookingStatus
{
    Booked,
    Arrived,
    Cancelled,
    Missed,
}

public sealed record Booking(
    long Id,
    string Haulier,
    string Container,
    string Vehicle,
    DateTimeOffset Slot,
    BookingStatus Status,
    int FeePence);

public enum Outcome
{
    Ok,
    NoSuchSlot,
    SlotFull,
    ShareReached,
    SlotStarted,
    ContainerAlreadyBooked,
    BadContainerNumber,
    BadRequest,
    NoSuchBooking,
    BookingClosed,
    TooEarly,
    TooLate,
    KeyReused,
}

public sealed record GateResult(Outcome Outcome, Booking? Booking = null)
{
    [JsonIgnore]
    public bool Ok => Outcome == Outcome.Ok;
}

public sealed record SlotView(DateTimeOffset Start, int Lorries, int Booked)
{
    public int Free => Math.Max(0, Lorries - Booked);
}

[JsonSourceGenerationOptions(
    PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase,
    DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    UseStringEnumConverter = true)]
[JsonSerializable(typeof(GateCommand))]
[JsonSerializable(typeof(GateResult))]
[JsonSerializable(typeof(GateState))]
public sealed partial class GateJson : JsonSerializerContext
{
    public static byte[] Encode(GateCommand command) => JsonSerializer.SerializeToUtf8Bytes(command, Default.GateCommand);

    public static GateResult DecodeResult(byte[] bytes) => JsonSerializer.Deserialize(bytes, Default.GateResult)!;
}
