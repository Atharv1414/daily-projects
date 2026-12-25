using System.Globalization;

namespace Promotions.Core.Domain;

public static class Money
{
    /// <summary>Whole pence as pounds, such as <c>£3.05</c> or <c>-£0.40</c>.</summary>
    public static string Format(long pence)
    {
        var sign = pence < 0 ? "-" : string.Empty;
        var size = Math.Abs(pence);
        return string.Create(CultureInfo.InvariantCulture, $"{sign}£{size / 100}.{size % 100:00}");
    }
}
