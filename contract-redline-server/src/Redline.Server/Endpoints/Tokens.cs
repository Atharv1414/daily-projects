using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using Microsoft.Extensions.Options;
using Microsoft.IdentityModel.JsonWebTokens;
using Microsoft.IdentityModel.Tokens;

namespace Redline.Server.Endpoints;

/// <summary>
/// Signs and checks access tokens. A token says who someone is; which side they are on and what they
/// may do is looked up per contract, so removing a person takes effect without waiting for expiry.
/// </summary>
public sealed class Tokens
{
    public const string Issuer = "redline";

    private readonly RedlineOptions _options;
    private readonly TimeProvider _clock;
    private readonly SymmetricSecurityKey _key;

    public Tokens(IOptions<RedlineOptions> options, IHostEnvironment environment, TimeProvider clock)
    {
        ArgumentNullException.ThrowIfNull(options);
        (_options, _clock) = (options.Value, clock);
        var configured = Encoding.UTF8.GetBytes(_options.SigningKey);
        if (configured.Length < 32 && !(configured.Length == 0 && environment.IsDevelopment()))
        {
            throw new InvalidOperationException("Set Redline:SigningKey to at least 32 bytes.");
        }

        _key = new SymmetricSecurityKey(configured.Length == 0 ? RandomNumberGenerator.GetBytes(32) : configured);
    }

    public TokenValidationParameters Validation => new()
    {
        ValidIssuer = Issuer,
        ValidAudience = Issuer,
        IssuerSigningKey = _key,
        ValidAlgorithms = [SecurityAlgorithms.HmacSha256],
        NameClaimType = JwtRegisteredClaimNames.Sub,
        ClockSkew = TimeSpan.FromSeconds(30),
    };

    public string Issue(string user)
    {
        var now = _clock.GetUtcNow().UtcDateTime;
        return new JsonWebTokenHandler().CreateToken(new SecurityTokenDescriptor
        {
            Issuer = Issuer,
            Audience = Issuer,
            Subject = new ClaimsIdentity([new Claim(JwtRegisteredClaimNames.Sub, user)]),
            IssuedAt = now,
            NotBefore = now,
            Expires = now.AddMinutes(_options.TokenMinutes),
            SigningCredentials = new SigningCredentials(_key, SecurityAlgorithms.HmacSha256),
        });
    }
}

internal static class PrincipalExtensions
{
    public static string UserName(this ClaimsPrincipal principal) =>
        principal.Identity?.Name ?? throw new AccessDeniedException("The token has no subject.");
}
