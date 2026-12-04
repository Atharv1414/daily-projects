namespace Screening.Api.Auth;

public sealed class AuthOptions
{
    public const string Section = "Auth";

    public Dictionary<string, StaffKey> Staff { get; init; } = new(StringComparer.Ordinal);
}

/// <summary>An API key, stored only as its SHA-256 hash in hex, with the roles it grants.</summary>
public sealed class StaffKey
{
    public string KeySha256 { get; set; } = "";

    public IReadOnlyList<string> Roles { get; init; } = [];
}

/// <summary>
/// The online banking channel submits payments; analysts investigate; seniors approve outcomes and claims;
/// auditors read everything and change nothing.
/// </summary>
public static class Policies
{
    public const string Submit = "submit";
    public const string Investigate = "investigate";
    public const string Approve = "approve";
    public const string Read = "read";
}
