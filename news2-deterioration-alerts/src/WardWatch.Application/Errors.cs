namespace WardWatch.Application;

/// <summary>The ingest queue is full; the device should keep its buffer and retry shortly.</summary>
public sealed class OverloadedException(string message) : Exception(message);

public sealed class ValidationException(string message, IReadOnlyList<string> errors) : Exception(message)
{
    public IReadOnlyList<string> Errors { get; } = errors;
}
