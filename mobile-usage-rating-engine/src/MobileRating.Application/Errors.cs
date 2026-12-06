namespace MobileRating.Application;

/// <summary>Base type for errors the API maps to problem-details responses.</summary>
public abstract class RatingException(string message) : Exception(message);

public sealed class NotFoundException(string message) : RatingException(message);

public sealed class ConflictException(string message) : RatingException(message);

public sealed class ValidationException(string message, IReadOnlyList<string> errors) : RatingException(message)
{
    public IReadOnlyList<string> Errors { get; } = errors;
}
