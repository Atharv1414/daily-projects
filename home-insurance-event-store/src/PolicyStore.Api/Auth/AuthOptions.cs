namespace PolicyStore.Api.Auth;

public sealed class AuthOptions
{
    public const string Section = "Auth";

    public Dictionary<string, StaffKey> Staff { get; init; } = new(StringComparer.Ordinal);
}

/// <summary>A staff API key, stored only as its SHA-256 hash in hex, with the roles it grants.</summary>
public sealed class StaffKey
{
    public string KeySha256 { get; set; } = "";

    public IReadOnlyList<string> Roles { get; init; } = [];
}

/// <summary>Underwriters change cover, claims handlers handle claims, auditors read, admins run projections.</summary>
public static class Policies
{
    public const string Read = "read";
    public const string Underwrite = "underwrite";
    public const string Claims = "claims";
    public const string Admin = "admin";
}
