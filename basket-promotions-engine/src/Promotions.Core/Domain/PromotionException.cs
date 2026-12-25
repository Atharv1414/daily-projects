namespace Promotions.Core.Domain;

/// <summary>The request cannot be carried out as asked. The message is safe to show to the caller.</summary>
public sealed class PromotionException : Exception
{
    public PromotionException()
    {
    }

    public PromotionException(string message)
        : base(message)
    {
    }

    public PromotionException(string message, Exception innerException)
        : base(message, innerException)
    {
    }
}
