namespace Promotions.Core.Domain;

/// <summary>Where the shop is. Promotion law differs between the UK nations.</summary>
public enum Nation
{
    England,
    Scotland,
    Wales,
    NorthernIreland,
}

/// <summary>Something on the shelf. All money in this solution is whole pence.</summary>
/// <param name="Sku">Unique stock code.</param>
/// <param name="Name">Name printed on the receipt.</param>
/// <param name="PricePence">Shelf price.</param>
/// <param name="Department">Merchandising department, such as <c>bakery</c>.</param>
/// <param name="Tags">Free labels that offers can select on.</param>
/// <param name="LessHealthy">In scope of the high fat, salt and sugar (HFSS) promotion rules.</param>
/// <param name="AlcoholUnits">UK units of alcohol in the pack, or zero.</param>
public sealed record Product(
    string Sku,
    string Name,
    long PricePence,
    string Department,
    IReadOnlyList<string> Tags,
    bool LessHealthy = false,
    decimal AlcoholUnits = 0m)
{
    public bool IsAlcohol => AlcoholUnits > 0;
}

/// <summary>Chooses products by code, department or tag. The lists are joined with OR; exclusions always win.</summary>
public sealed record Selector
{
    public IReadOnlyList<string> Skus { get; init; } = [];

    public IReadOnlyList<string> Departments { get; init; } = [];

    public IReadOnlyList<string> Tags { get; init; } = [];

    public IReadOnlyList<string> ExcludeTags { get; init; } = [];

    /// <summary>True when the selector names nothing at all, which offers reject as a likely mistake.</summary>
    public bool IsEmpty => Skus.Count == 0 && Departments.Count == 0 && Tags.Count == 0;

    public static Selector Tag(params string[] tags) => new() { Tags = tags };

    public static Selector Sku(params string[] skus) => new() { Skus = skus };

    public static Selector Department(params string[] departments) => new() { Departments = departments };

    public bool Matches(Product product)
    {
        ArgumentNullException.ThrowIfNull(product);
        if (ExcludeTags.Any(product.Tags.Contains))
        {
            return false;
        }

        return Skus.Contains(product.Sku)
            || Departments.Contains(product.Department)
            || Tags.Any(product.Tags.Contains);
    }
}
