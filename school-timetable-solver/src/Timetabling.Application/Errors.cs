namespace Timetabling.Application;

/// <summary>Base type for errors the API maps to problem-details responses.</summary>
public abstract class TimetablingException(string message) : Exception(message);

public sealed class NotFoundException(string message) : TimetablingException(message);

public sealed class ConflictException(string message) : TimetablingException(message);

/// <summary>The solve queue is full; the client should retry later (HTTP 503).</summary>
public sealed class BusyException(string message) : TimetablingException(message);

public sealed class ValidationException(string message, IReadOnlyList<string> errors) : TimetablingException(message)
{
    public IReadOnlyList<string> Errors { get; } = errors;
}
