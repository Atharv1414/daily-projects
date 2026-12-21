namespace Safeguarding.Application;

public enum ErrorKind
{
    Invalid,
    NotFound,
    Conflict,
}

/// <summary>A problem the caller can understand and fix. Anything else is a bug.</summary>
public sealed class SafeguardingException(ErrorKind kind, string message) : Exception(message)
{
    public ErrorKind Kind { get; } = kind;

    public static SafeguardingException Invalid(string message) => new(ErrorKind.Invalid, message);

    public static SafeguardingException NotFound(string message) => new(ErrorKind.NotFound, message);

    public static SafeguardingException Conflict(string message) => new(ErrorKind.Conflict, message);
}
