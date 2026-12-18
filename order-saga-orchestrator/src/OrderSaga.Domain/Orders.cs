using System.Text.RegularExpressions;

namespace OrderSaga.Domain;

/// <summary>One basket line as the shop front sends it. Prices are never trusted from the client.</summary>
public sealed record OrderLineRequest(string Sku, int Quantity);

/// <summary>A checkout request. <see cref="PaymentToken"/> is an opaque token from the card vault, never a card number.</summary>
public sealed record OrderRequest(string CustomerId, IReadOnlyList<OrderLineRequest> Lines, string DeliveryPostcode, string PaymentToken);

/// <summary>A priced line, using the catalogue price at the moment the order was accepted.</summary>
public sealed record OrderLine(string Sku, int Quantity, long UnitPricePence)
{
    public long LinePence => UnitPricePence * Quantity;
}

/// <summary>The accepted order the saga carries. Immutable once the saga starts.</summary>
public sealed record Order(string CustomerId, IReadOnlyList<OrderLine> Lines, string DeliveryPostcode, string PaymentToken, long DeliveryPence)
{
    public long SubtotalPence => Lines.Sum(l => l.LinePence);

    public long TotalPence => SubtotalPence + DeliveryPence;
}

/// <summary>Validates and prices a request against the catalogue. Returns every problem, not just the first.</summary>
public static partial class OrderPricing
{
    public const int MaxLines = 20;
    public const int MaxQuantityPerLine = 10;

    /// <summary>Free delivery at or above £50, otherwise £3.95.</summary>
    public const long FreeDeliveryThresholdPence = 5_000;
    public const long StandardDeliveryPence = 395;

    public static (Order? Order, IReadOnlyDictionary<string, string[]> Errors) Price(OrderRequest request, IReadOnlyDictionary<string, long> catalogue)
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentNullException.ThrowIfNull(catalogue);
        var errors = new Dictionary<string, List<string>>(StringComparer.Ordinal);
        void Add(string field, string message)
        {
            if (!errors.TryGetValue(field, out var list))
            {
                errors[field] = list = [];
            }

            list.Add(message);
        }

        if (string.IsNullOrWhiteSpace(request.CustomerId) || request.CustomerId.Length > 64)
        {
            Add("customerId", "Customer id is required and at most 64 characters.");
        }

        var postcode = NormalisePostcode(request.DeliveryPostcode);
        if (postcode is null)
        {
            Add("deliveryPostcode", "Enter a full UK postcode, for example LS1 4AP.");
        }

        if (string.IsNullOrWhiteSpace(request.PaymentToken) || !request.PaymentToken.StartsWith("tok_", StringComparison.Ordinal))
        {
            Add("paymentToken", "A vault payment token (tok_…) is required.");
        }

        var lines = request.Lines ?? [];
        if (lines.Count is 0 or > MaxLines)
        {
            Add("lines", $"An order needs between 1 and {MaxLines} lines.");
        }

        var priced = new List<OrderLine>();
        foreach (var group in lines.GroupBy(l => l.Sku, StringComparer.Ordinal))
        {
            var quantity = group.Sum(l => l.Quantity);
            if (group.Any(l => l.Quantity <= 0))
            {
                Add($"lines[{group.Key}]", "Quantity must be positive.");
                continue;
            }

            if (quantity > MaxQuantityPerLine)
            {
                Add($"lines[{group.Key}]", $"At most {MaxQuantityPerLine} of one item per order.");
                continue;
            }

            if (!catalogue.TryGetValue(group.Key, out var price))
            {
                Add($"lines[{group.Key}]", "Unknown product.");
                continue;
            }

            priced.Add(new OrderLine(group.Key, quantity, price));
        }

        if (errors.Count > 0)
        {
            return (null, errors.ToDictionary(e => e.Key, e => e.Value.ToArray(), StringComparer.Ordinal));
        }

        var subtotal = priced.Sum(l => l.LinePence);
        var delivery = subtotal >= FreeDeliveryThresholdPence ? 0 : StandardDeliveryPence;
        return (new Order(request.CustomerId.Trim(), priced, postcode!, request.PaymentToken, delivery), new Dictionary<string, string[]>());
    }

    /// <summary>Upper-cases and re-spaces a UK postcode ("ls14ap" → "LS1 4AP"), or null if it is not one.</summary>
    public static string? NormalisePostcode(string? raw)
    {
        if (string.IsNullOrWhiteSpace(raw))
        {
            return null;
        }

        var compact = raw.Replace(" ", string.Empty, StringComparison.Ordinal).ToUpperInvariant();
        if (!PostcodePattern().IsMatch(compact))
        {
            return null;
        }

        return $"{compact[..^3]} {compact[^3..]}";
    }

    /// <summary>The outward area letters ("LS1 4AP" → "LS", "G2 1DY" → "G").</summary>
    public static string Area(string postcode)
    {
        ArgumentNullException.ThrowIfNull(postcode);
        return new string(postcode.TakeWhile(char.IsLetter).ToArray());
    }

    [GeneratedRegex("^[A-Z]{1,2}[0-9][A-Z0-9]?[0-9][A-Z]{2}$")]
    private static partial Regex PostcodePattern();
}
