namespace AdDecisioning.Application;

/// <summary>Base type for errors the API maps to problem-details responses.</summary>
public abstract class AdServerException(string message) : Exception(message);

public sealed class NotFoundException(string message) : AdServerException(message);

public sealed class ConflictException(string message) : AdServerException(message);

public sealed class PreconditionFailedException(string message) : AdServerException(message);

/// <summary>The write queue is full; the caller should retry after a short pause.</summary>
public sealed class OverloadedException(string message) : AdServerException(message);

public sealed class ValidationException(string message, IReadOnlyList<string> errors) : AdServerException(message)
{
    public IReadOnlyList<string> Errors { get; } = errors;
}
