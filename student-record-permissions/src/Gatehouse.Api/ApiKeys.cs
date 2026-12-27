using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Options;

namespace Gatehouse.Api;

/// <summary>An application allowed to call the service. Only the SHA-256 of its key is configured.</summary>
public sealed record ClientSettings
{
    public string Name { get; init; } = "";

    public string KeySha256 { get; init; } = "";

    /// <summary>reader, writer or admin. Each includes the one before.</summary>
    public string Role { get; init; } = Roles.Reader;
}

public static class Roles
{
    public const string Reader = "reader";
    public const string Writer = "writer";
    public const string Admin = "admin";

    public static readonly string[] CanWrite = [Writer, Admin];
    public static readonly string[] All = [Reader, Writer, Admin];
}

public sealed class ApiKeyHandler(
    IOptionsMonitor<AuthenticationSchemeOptions> options,
    IOptions<GatehouseSettings> settings,
    ILoggerFactory logger,
    UrlEncoder encoder) : AuthenticationHandler<AuthenticationSchemeOptions>(options, logger, encoder)
{
    public const string SchemeName = "ApiKey";
    public const string HeaderName = "X-Api-Key";

    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        if (!Request.Headers.TryGetValue(HeaderName, out var key) || key.Count != 1)
        {
            return Task.FromResult(AuthenticateResult.NoResult());
        }

        // These are long random keys, not passwords, so one fast hash is enough. The comparison takes
        // the same time wherever the first difference is, and every client is compared.
        var given = SHA256.HashData(Encoding.UTF8.GetBytes(key[0]!));
        ClientSettings? match = null;
        foreach (var client in settings.Value.Clients)
        {
            if (CryptographicOperations.FixedTimeEquals(given, Convert.FromHexString(client.KeySha256)))
            {
                match = client;
            }
        }

        if (match is null)
        {
            return Task.FromResult(AuthenticateResult.Fail("Unknown API key."));
        }

        var identity = new ClaimsIdentity([new Claim(ClaimTypes.Name, match.Name), new Claim(ClaimTypes.Role, match.Role)], SchemeName);
        return Task.FromResult(AuthenticateResult.Success(new AuthenticationTicket(new ClaimsPrincipal(identity), SchemeName)));
    }
}
