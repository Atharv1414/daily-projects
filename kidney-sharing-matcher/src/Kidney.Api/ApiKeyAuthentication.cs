using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using Kidney.Application;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Options;

namespace Kidney.Api;

public sealed class UserOptions
{
    public string Name { get; set; } = string.Empty;

    /// <summary>Missing for the national team.</summary>
    public string? Centre { get; set; }

    public string KeyFromEnvironment { get; set; } = string.Empty;

    /// <summary>Ignored in Production.</summary>
    public string DemoKey { get; set; } = string.Empty;
}

/// <summary>Reads <c>X-Api-Key</c>. Keys are hashed before comparing, so a wrong key takes as long as a right one.</summary>
public sealed class ApiKeyHandler(
    IOptionsMonitor<AuthenticationSchemeOptions> options,
    ILoggerFactory logger,
    UrlEncoder encoder,
    IConfiguration configuration,
    IHostEnvironment environment) : AuthenticationHandler<AuthenticationSchemeOptions>(options, logger, encoder)
{
    public const string SchemeName = "ApiKey";
    private const string CentreClaim = "centre";

    public static Actor ActorOf(ClaimsPrincipal user)
    {
        ArgumentNullException.ThrowIfNull(user);
        return new Actor(user.Identity!.Name!, user.FindFirstValue(CentreClaim));
    }

    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        if (!Request.Headers.TryGetValue("X-Api-Key", out var sent) || sent is not [{ Length: > 0 } key])
        {
            return Task.FromResult(AuthenticateResult.NoResult());
        }

        var hash = SHA256.HashData(Encoding.UTF8.GetBytes(key));
        UserOptions? match = null;
        foreach (var user in configuration.GetSection("Users").Get<UserOptions[]>() ?? [])
        {
            var expected = Environment.GetEnvironmentVariable(user.KeyFromEnvironment);
            if (string.IsNullOrEmpty(expected) && !environment.IsProduction())
            {
                expected = user.DemoKey;
            }

            if (!string.IsNullOrEmpty(expected)
                && CryptographicOperations.FixedTimeEquals(hash, SHA256.HashData(Encoding.UTF8.GetBytes(expected))))
            {
                match = user;
            }
        }

        if (match is null)
        {
            return Task.FromResult(AuthenticateResult.Fail("Unknown key"));
        }

        var identity = new ClaimsIdentity([new Claim(ClaimTypes.Name, match.Name)], SchemeName);
        if (match.Centre is not null)
        {
            identity.AddClaim(new Claim(CentreClaim, match.Centre));
        }

        return Task.FromResult(AuthenticateResult.Success(new AuthenticationTicket(new ClaimsPrincipal(identity), SchemeName)));
    }
}
