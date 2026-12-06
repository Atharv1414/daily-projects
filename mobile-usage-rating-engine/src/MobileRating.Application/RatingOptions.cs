using System.ComponentModel.DataAnnotations;

namespace MobileRating.Application;

/// <summary>Settings bound from the <c>Rating</c> configuration section.</summary>
public sealed class RatingOptions
{
    public const string Section = "Rating";

    [Required]
    public string ConnectionString { get; set; } = "Data Source=rating.db";

    /// <summary>Rating workers in the ingestion pipeline. Subscribers are hashed to a worker, so order is kept per subscriber.</summary>
    [Range(1, 64)]
    public int Workers { get; set; } = 4;

    /// <summary>Records a worker gathers before it opens a transaction.</summary>
    [Range(1, 10_000)]
    public int BatchSize { get; set; } = 500;

    /// <summary>Bounded channel capacity per worker; a full channel makes the reader wait (back-pressure).</summary>
    [Range(1, 100_000)]
    public int ChannelCapacity { get; set; } = 2_000;

    /// <summary>How many times a transaction is retried when SQLite reports the database is busy.</summary>
    [Range(0, 10)]
    public int BusyRetries { get; set; } = 5;
}
