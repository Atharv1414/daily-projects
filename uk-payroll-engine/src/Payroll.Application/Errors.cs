namespace Payroll.Application;

/// <summary>Failures the API turns into specific status codes. Anything else is a bug and becomes a 500.</summary>
public abstract class AppException(string message) : Exception(message);

public sealed class NotFoundException(string what) : AppException($"{what} was not found.");

/// <summary>The request clashes with current state: a duplicate, a stale version, or a run in the wrong status.</summary>
public sealed class ConflictException(string message) : AppException(message);

/// <summary>The caller is authenticated but this action breaks a control, such as approving your own run.</summary>
public sealed class ControlViolationException(string message) : AppException(message);

public sealed class ValidationException(IReadOnlyDictionary<string, string[]> errors)
    : AppException("The request is not valid.")
{
    public IReadOnlyDictionary<string, string[]> Errors { get; } = errors;

    public static ValidationException For(string field, string message) => new(new Dictionary<string, string[]> { [field] = [message] });
}
