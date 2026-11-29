namespace Payroll.Api.Auth;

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

/// <summary>Clerks prepare runs, managers approve and finalise them, auditors only read.</summary>
public static class Policies
{
    public const string Read = "read";
    public const string Operate = "operate";
    public const string Approve = "approve";
}
