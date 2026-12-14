using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Options;
using WardWatch.Domain;

namespace WardWatch.Api.Auth;

/// <summary>API clients, each stored only as a SHA-256 hash of its key plus the roles it holds.</summary>
public sealed class ApiKeyOptions
{
    public const string Section = "Auth";

    public Dictionary<string, ApiClient> Clients { get; init; } = new(StringComparer.Ordinal);
}

public sealed class ApiClient
{
    public string KeySha256 { get; set; } = string.Empty;

    public IReadOnlyList<string> Roles { get; init; } = [];
}

/// <summary>Devices upload observations, clinicians act on alerts, viewers (bed managers) only read.</summary>
public static class Policies
{
    public const string Device = "device";
    public const string Clinician = "clinician";
    public const string Read = "read";

    public static readonly string[] ClinicalRoles = Enum.GetNames<Responder>();

    /// <summary>The highest rung of the escalation ladder the caller holds, or null for non-clinicians.</summary>
    public static Responder? ResponderOf(ClaimsPrincipal user)
    {
        ArgumentNullException.ThrowIfNull(user);
        return Enum.GetValues<Responder>().Where(r => user.IsInRole(r.ToString())).Select(r => (Responder?)r).Max();
    }
}

/// <summary>Authenticates <c>X-Api-Key</c> with a constant-time hash comparison.</summary>
public sealed class ApiKeyHandler(
    IOptionsMonitor<AuthenticationSchemeOptions> scheme,
    IOptionsMonitor<ApiKeyOptions> keys,
    ILoggerFactory loggers,
    UrlEncoder encoder) : AuthenticationHandler<AuthenticationSchemeOptions>(scheme, loggers, encoder)
{
    public const string SchemeName = "ApiKey";
    public const string Header = "X-Api-Key";

    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        if (!Request.Headers.TryGetValue(Header, out var given))
        {
            return Task.FromResult(AuthenticateResult.NoResult());
        }

        var hash = SHA256.HashData(Encoding.UTF8.GetBytes(given.ToString()));
        foreach (var (name, client) in keys.CurrentValue.Clients)
        {
            if (TryHex(client.KeySha256, out var expected) && CryptographicOperations.FixedTimeEquals(hash, expected))
            {
                var claims = client.Roles.Select(r => new Claim(ClaimTypes.Role, r)).Append(new Claim(ClaimTypes.Name, name));
                var principal = new ClaimsPrincipal(new ClaimsIdentity(claims, SchemeName));
                return Task.FromResult(AuthenticateResult.Success(new AuthenticationTicket(principal, SchemeName)));
            }
        }

        return Task.FromResult(AuthenticateResult.Fail("Unknown API key."));
    }

    private static bool TryHex(string hex, out byte[] bytes)
    {
        try
        {
            bytes = Convert.FromHexString(hex);
            return bytes.Length == SHA256.HashSizeInBytes;
        }
        catch (FormatException)
        {
            bytes = [];
            return false;
        }
    }
}
