using System.ComponentModel.DataAnnotations;

namespace Gatehouse.Api;

public sealed class GatehouseSettings : IValidatableObject
{
    public const string Section = "Gatehouse";

    [Required]
    public string Database { get; init; } = "gatehouse.db";

    [Range(0, 60)]
    public double StalenessSeconds { get; init; } = 5;

    [Range(2, 10_000_000)]
    public int CacheCapacity { get; init; } = 200_000;

    public IReadOnlyList<ClientSettings> Clients { get; init; } = [];

    public IEnumerable<ValidationResult> Validate(ValidationContext validationContext)
    {
        foreach (var client in Clients)
        {
            if (client.Name.Length == 0 || client.KeySha256.Length != 64 || !client.KeySha256.All(char.IsAsciiHexDigit) || !Roles.All.Contains(client.Role))
            {
                yield return new ValidationResult($"Client '{client.Name}' needs a name, a SHA-256 key hash in hex and a role of reader, writer or admin.");
            }
        }
    }
}
