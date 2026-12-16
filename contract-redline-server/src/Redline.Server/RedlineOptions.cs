using System.ComponentModel.DataAnnotations;

namespace Redline.Server;

/// <summary>Settings from the "Redline" section, checked at start-up.</summary>
public sealed class RedlineOptions
{
    [Required]
    public string DatabasePath { get; set; } = "redline.db";

    /// <summary>HMAC key for access tokens. Development makes a random one; elsewhere it has to be set.</summary>
    public string SigningKey { get; set; } = string.Empty;

    [Range(1, 24 * 60)]
    public int TokenMinutes { get; set; } = 60;

    [Range(1, 5_000)]
    public int MaxBatch { get; set; } = 500;
}
