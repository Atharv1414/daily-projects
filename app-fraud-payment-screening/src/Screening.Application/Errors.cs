namespace Screening.Application;

/// <summary>Failures the API turns into specific status codes. Anything else is a bug and becomes a 500.</summary>
public abstract class AppException(string message) : Exception(message);

public sealed class NotFoundException(string what) : AppException($"{what} was not found.");

/// <summary>The request clashes with current state: a reused idempotency key, a stale version, a closed case.</summary>
public sealed class ConflictException(string message) : AppException(message);

/// <summary>Authenticated, but the action breaks a control such as four-eyes approval.</summary>
public sealed class ControlViolationException(string message) : AppException(message);

/// <summary>The screening queue stayed full for longer than the caller was willing to wait.</summary>
public sealed class OverloadedException(string message) : AppException(message);

public sealed class ValidationException(IReadOnlyDictionary<string, string[]> errors)
    : AppException("The request is not valid.")
{
    public IReadOnlyDictionary<string, string[]> Errors { get; } = errors;

    public static ValidationException For(string field, string message) => new(new Dictionary<string, string[]> { [field] = [message] });
}
