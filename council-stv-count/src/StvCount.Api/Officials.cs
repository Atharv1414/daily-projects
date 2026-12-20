using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Options;

namespace StvCount.Api;

public static class Roles
{
    public const string Scanner = "scanner";
    public const string Adjudicator = "adjudicator";
    public const string ReturningOfficer = "returning-officer";
}

/// <summary>A person allowed into the count. Only the SHA-256 of their access token is configured.</summary>
public sealed class Official
{
    public required string Name { get; init; }

    public required string Role { get; init; }

    public required string TokenSha256 { get; init; }
}

public sealed class OfficialsOptions : AuthenticationSchemeOptions
{
    public IList<Official> Officials { get; } = [];
}

/// <summary>Bearer-token sign-in against the configured list of officials.</summary>
public sealed class OfficialsHandler(IOptionsMonitor<OfficialsOptions> options, ILoggerFactory logger, UrlEncoder encoder)
    : AuthenticationHandler<OfficialsOptions>(options, logger, encoder)
{
    public const string Scheme_ = "Officials";

    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        var header = Request.Headers.Authorization.ToString();
        const string prefix = "Bearer ";
        if (!header.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
        {
            return Task.FromResult(AuthenticateResult.NoResult());
        }

        var presented = SHA256.HashData(Encoding.UTF8.GetBytes(header[prefix.Length..].Trim()));
        var official = Options.Officials.FirstOrDefault(
            o => CryptographicOperations.FixedTimeEquals(presented, Convert.FromHexString(o.TokenSha256)));
        if (official is null)
        {
            return Task.FromResult(AuthenticateResult.Fail("Unknown token."));
        }

        var identity = new ClaimsIdentity(
            [new Claim(ClaimTypes.Name, official.Name), new Claim(ClaimTypes.Role, official.Role)], Scheme.Name);
        return Task.FromResult(AuthenticateResult.Success(new(new ClaimsPrincipal(identity), Scheme.Name)));
    }
}
