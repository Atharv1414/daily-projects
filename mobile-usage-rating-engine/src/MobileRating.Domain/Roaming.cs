namespace MobileRating.Domain;

/// <summary>Where the subscriber was when the usage happened.</summary>
public enum RoamingZone
{
    Home,
    Europe,
    RestOfWorld,
}

/// <summary>Maps the visited network's country to a roaming zone.</summary>
public static class Roaming
{
    private static readonly HashSet<string> EuropeZone = new(StringComparer.Ordinal)
    {
        "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU",
        "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE", "IS", "LI", "NO", "CH", "GI", "IM", "JE", "GG",
    };

    public static RoamingZone ZoneFor(string country) => country switch
    {
        "GB" => RoamingZone.Home,
        _ when EuropeZone.Contains(country) => RoamingZone.Europe,
        _ => RoamingZone.RestOfWorld,
    };
}
