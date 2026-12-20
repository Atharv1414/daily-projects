namespace StvCount.Application;

public enum ErrorKind
{
    Invalid,
    NotFound,
    Conflict,
}

/// <summary>A refusal that the caller can act on. The API turns it into problem details.</summary>
public sealed class CountingException(ErrorKind kind, string message) : Exception(message)
{
    public ErrorKind Kind { get; } = kind;
}
