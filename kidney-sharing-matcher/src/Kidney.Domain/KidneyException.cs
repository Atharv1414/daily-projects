namespace Kidney.Domain;

/// <summary>Something the caller got wrong: bad input, or an action the current state does not allow.</summary>
public class KidneyException : Exception
{
    public KidneyException(string code, string message)
        : base(message) => Code = code;

    /// <summary>A stable, machine-readable reason.</summary>
    public string Code { get; }
}
