using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Options;

namespace Promotions.Api;

/// <summary>A caller. Only the SHA-256 of its key is kept in configuration.</summary>
public sealed class ApiClient
{
    public required string Name { get; init; }

    public required string Role { get; init; }

    public required string KeySha256 { get; init; }
}

public sealed class ApiKeyOptions : AuthenticationSchemeOptions
{
    public IList<ApiClient> Clients { get; init; } = [];
}

public static class Roles
{
    /// <summary>Quotes, sales and returns.</summary>
    public const string Till = "till";

    /// <summary>Publishes catalogues and runs impact checks.</summary>
    public const string Pricing = "pricing";
}

public sealed class ApiKeyHandler(IOptionsMonitor<ApiKeyOptions> options, ILoggerFactory logger, UrlEncoder encoder)
    : AuthenticationHandler<ApiKeyOptions>(options, logger, encoder)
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
        ApiClient? match = null;
        foreach (var client in Options.Clients)
        {
            // Compare against every client in constant time, so timing says nothing about how close a guess was.
            if (CryptographicOperations.FixedTimeEquals(hash, Convert.FromHexString(client.KeySha256)))
            {
                match = client;
            }
        }

        if (match is null)
        {
            return Task.FromResult(AuthenticateResult.Fail("Unknown API key."));
        }

        var identity = new ClaimsIdentity(
            [new Claim(ClaimTypes.Name, match.Name), new Claim(ClaimTypes.Role, match.Role)], SchemeName);
        return Task.FromResult(AuthenticateResult.Success(new AuthenticationTicket(new ClaimsPrincipal(identity), SchemeName)));
    }
}
