using System.Text.Json.Serialization;
using System.Text.RegularExpressions;

namespace PolicyStore.Domain;

public enum PropertyType
{
    Detached,
    SemiDetached,
    Terraced,
    Flat,
    Bungalow,
}

public enum FloodRisk
{
    Low,
    Medium,
    High,
}

public enum PaymentPlan
{
    Annual,
    Monthly,
}

public enum Peril
{
    Unspecified,
    EscapeOfWater,
    Storm,
    Flood,
    Fire,
    Theft,
    AccidentalDamage,
    Subsidence,
}

/// <summary>The insured home. The postcode is normalised to upper case with a single space.</summary>
public sealed record RiskAddress(string Postcode, PropertyType PropertyType, int YearBuilt, int Bedrooms, FloodRisk FloodRisk)
{
    private static readonly Regex UkPostcode = new(
        @"^(GIR 0AA|[A-PR-UWYZ][A-HK-Y]?\d[A-Z\d]? \d[ABD-HJLNP-UW-Z]{2})$",
        RegexOptions.Compiled | RegexOptions.CultureInvariant,
        TimeSpan.FromMilliseconds(100));

    /// <summary>The letters before the first digit, e.g. "LS" for "LS6 2AB".</summary>
    [JsonIgnore]
    public string PostcodeArea => new([.. Postcode.TakeWhile(char.IsLetter)]);

    public static string NormalisePostcode(string raw)
    {
        ArgumentNullException.ThrowIfNull(raw);
        var compact = new string([.. raw.Where(c => !char.IsWhiteSpace(c))]).ToUpperInvariant();
        return compact.Length < 5 ? compact : $"{compact[..^3]} {compact[^3..]}";
    }

    public IEnumerable<string> Validate(int currentYear)
    {
        if (!UkPostcode.IsMatch(Postcode))
        {
            yield return $"'{Postcode}' is not a valid UK postcode.";
        }

        if (YearBuilt < 1600 || YearBuilt > currentYear)
        {
            yield return $"Year built must be between 1600 and {currentYear}.";
        }

        if (Bedrooms is < 0 or > 12)
        {
            yield return "Bedrooms must be between 0 and 12.";
        }
    }
}

/// <summary>What is insured and for how much. A sum insured of zero means that section is not taken.</summary>
public sealed record Cover(Money BuildingsSumInsured, Money ContentsSumInsured, Money VoluntaryExcess, bool AccidentalDamage)
{
    public static readonly Money[] AllowedVoluntaryExcess =
        [Money.Zero, Money.FromPounds(100), Money.FromPounds(250), Money.FromPounds(500), Money.FromPounds(1000)];

    [JsonIgnore]
    public bool HasBuildings => BuildingsSumInsured > Money.Zero;

    [JsonIgnore]
    public bool HasContents => ContentsSumInsured > Money.Zero;

    public IEnumerable<string> Validate()
    {
        if (BuildingsSumInsured.IsNegative || ContentsSumInsured.IsNegative)
        {
            yield return "Sums insured cannot be negative.";
        }

        if (!HasBuildings && !HasContents)
        {
            yield return "At least one of buildings or contents cover is required.";
        }

        if (!AllowedVoluntaryExcess.Contains(VoluntaryExcess))
        {
            yield return "Voluntary excess must be £0, £100, £250, £500 or £1,000.";
        }
    }

    /// <summary>Applies index-linking at renewal, rounding each sum insured up to the next £1,000.</summary>
    public Cover IndexLinked(decimal rate)
    {
        static Money RoundUp(Money m) => new((long)Math.Ceiling(m.Pence / 100_000m) * 100_000);
        return this with
        {
            BuildingsSumInsured = HasBuildings ? RoundUp(BuildingsSumInsured.Times(1 + rate)) : Money.Zero,
            ContentsSumInsured = HasContents ? RoundUp(ContentsSumInsured.Times(1 + rate)) : Money.Zero,
        };
    }
}

public sealed record PolicyHolder(string Name, DateOnly DateOfBirth, string Email);
