namespace SmartCharging.Application;

/// <summary>Base type for errors the API maps to problem-details responses.</summary>
public abstract class ChargingException(string message) : Exception(message);

public sealed class NotFoundException(string message) : ChargingException(message);

public sealed class ConflictException(string message) : ChargingException(message);

public sealed class ValidationException(string message, IReadOnlyList<string> errors) : ChargingException(message)
{
    public IReadOnlyList<string> Errors { get; } = errors;
}
