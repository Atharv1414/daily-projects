using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Options;

namespace Cgt.Api;

public sealed class UserOptions
{
    public string Name { get; set; } = string.Empty;

    public string Role { get; set; } = string.Empty;

    public string KeyFromEnvironment { get; set; } = string.Empty;

    /// <summary>Works only in Development and Testing.</summary>
    public string DemoKey { get; set; } = string.Empty;
}

/// <summary>Reads <c>X-Api-Key</c>. Keys are hashed before they are compared, so the comparison takes the same time whatever was sent.</summary>
public sealed class ApiKeyHandler(
    IOptionsMonitor<AuthenticationSchemeOptions> options,
    ILoggerFactory logger,
    UrlEncoder encoder,
    IConfiguration configuration,
    IHostEnvironment environment) : AuthenticationHandler<AuthenticationSchemeOptions>(options, logger, encoder)
{
    public const string SchemeName = "ApiKey";

    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        if (!Request.Headers.TryGetValue("X-Api-Key", out var sent) || sent.Count != 1 || string.IsNullOrEmpty(sent[0]))
        {
            return Task.FromResult(AuthenticateResult.NoResult());
        }

        var hash = SHA256.HashData(Encoding.UTF8.GetBytes(sent[0]!));
        UserOptions? match = null;
        foreach (var user in configuration.GetSection("Users").Get<UserOptions[]>() ?? [])
        {
            var key = Environment.GetEnvironmentVariable(user.KeyFromEnvironment);
            if (string.IsNullOrEmpty(key) && !environment.IsProduction())
            {
                key = user.DemoKey;
            }

            if (!string.IsNullOrEmpty(key) && CryptographicOperations.FixedTimeEquals(hash, SHA256.HashData(Encoding.UTF8.GetBytes(key))))
            {
                match = user;
            }
        }

        if (match is null)
        {
            return Task.FromResult(AuthenticateResult.Fail("Unknown key"));
        }

        var identity = new ClaimsIdentity([new(ClaimTypes.Name, match.Name), new(ClaimTypes.Role, match.Role)], SchemeName);
        return Task.FromResult(AuthenticateResult.Success(new AuthenticationTicket(new ClaimsPrincipal(identity), SchemeName)));
    }
}
