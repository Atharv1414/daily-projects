using System.Security.Claims;
using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Options;

namespace Safeguarding.Api;

public static class Roles
{
    /// <summary>Sends files and starts runs.</summary>
    public const string Operator = "operator";

    /// <summary>Works the breaks: proposes and approves manual matches.</summary>
    public const string Analyst = "analyst";
}

public sealed class KeyHolder
{
    public string Name { get; set; } = "";

    public string Role { get; set; } = "";

    /// <summary>SHA-256 of the key, in hex. The key itself is never stored.</summary>
    public string KeySha256 { get; set; } = "";
}

public sealed class ApiKeyOptions : AuthenticationSchemeOptions
{
    public IList<KeyHolder> People { get; } = [];
}

/// <summary>
/// One key per person, because the four-eyes rule is only worth anything if the service knows who is asking.
/// </summary>
public sealed class ApiKeyHandler(IOptionsMonitor<ApiKeyOptions> options, ILoggerFactory logger, UrlEncoder encoder)
    : AuthenticationHandler<ApiKeyOptions>(options, logger, encoder)
{
    public const string SchemeName = "ApiKey";

    protected override Task<AuthenticateResult> HandleAuthenticateAsync()
    {
        if (Request.Headers["X-Api-Key"] is not [{ Length: > 0 } key])
        {
            return Task.FromResult(AuthenticateResult.NoResult());
        }
        var hash = SHA256.HashData(Encoding.UTF8.GetBytes(key));
        KeyHolder? holder = null;
        foreach (var person in Options.People)
        {
            // Every key is compared, in constant time, so timing says nothing about which one was close.
            if (CryptographicOperations.FixedTimeEquals(hash, Convert.FromHexString(person.KeySha256)))
            {
                holder = person;
            }
        }
        if (holder is null)
        {
            return Task.FromResult(AuthenticateResult.Fail("Unknown key."));
        }
        var identity = new ClaimsIdentity(
            [new Claim(ClaimTypes.Name, holder.Name), new Claim(ClaimTypes.Role, holder.Role)], SchemeName);
        return Task.FromResult(AuthenticateResult.Success(
            new AuthenticationTicket(new ClaimsPrincipal(identity), SchemeName)));
    }
}
