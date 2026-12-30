namespace Cgt.Domain;

/// <summary>The figures cannot be worked out from what was given. The message is written for the person who has to fix it.</summary>
public class CgtException : Exception
{
    public CgtException()
    {
    }

    public CgtException(string message)
        : base(message)
    {
    }

    public CgtException(string message, Exception innerException)
        : base(message, innerException)
    {
    }
}

/// <summary>More shares were sold than the records say were held, which nearly always means a purchase is missing.</summary>
public sealed class ShortPositionException(string security, DateOnly date, Quantity missing)
    : CgtException($"{security}: on {date:yyyy-MM-dd} more shares were sold than were held. {missing} are missing. Is there a purchase, a transfer in or a split that has not been loaded?")
{
    public string Security { get; } = security;

    public DateOnly Date { get; } = date;

    public Quantity Missing { get; } = missing;
}
