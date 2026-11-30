namespace PolicyStore.EventStore;

/// <summary>An event ready to be written: type name, schema version and JSON payload.</summary>
public sealed record EventData(string Type, int SchemaVersion, string Payload);

/// <summary>An event as stored, with its place in the stream and in the global log.</summary>
public sealed record StoredEvent(
    long Position,
    string StreamId,
    int Version,
    string Type,
    int SchemaVersion,
    string Payload,
    string Metadata,
    DateTimeOffset RecordedAt);

public sealed record AppendResult(int FirstVersion, int NewVersion, long LastPosition, bool Duplicate);

public sealed record Snapshot(string StreamId, int Version, int SchemaVersion, string State, DateTimeOffset TakenAt);

/// <summary>Who did what, and why, written alongside every event.</summary>
public sealed record EventMetadata(string? CommandId, string? CorrelationId, string Actor, string CommandType);

public static class ExpectedVersion
{
    /// <summary>Skip the check (append wherever the stream is).</summary>
    public const int Any = -1;

    /// <summary>The stream must not exist yet.</summary>
    public const int NoStream = 0;
}

/// <summary>Another writer appended to the stream first.</summary>
public sealed class ConcurrencyException(string streamId, int expected, int actual)
    : Exception($"Stream {streamId} is at version {actual}, not {expected}.")
{
    public string StreamId { get; } = streamId;

    public int Expected { get; } = expected;

    public int Actual { get; } = actual;
}

/// <summary>An idempotency key was reused for a different stream.</summary>
public sealed class IdempotencyKeyReusedException(string commandId)
    : Exception($"Idempotency key {commandId} was already used for a different policy.");

public static class Iso
{
    public const string Format = "yyyy-MM-dd'T'HH:mm:ss.fffffff'Z'";

    public static string Write(DateTimeOffset value) =>
        value.UtcDateTime.ToString(Format, System.Globalization.CultureInfo.InvariantCulture);

    public static DateTimeOffset Read(string value) =>
        DateTimeOffset.ParseExact(value, Format, System.Globalization.CultureInfo.InvariantCulture,
            System.Globalization.DateTimeStyles.AssumeUniversal | System.Globalization.DateTimeStyles.AdjustToUniversal);
}
