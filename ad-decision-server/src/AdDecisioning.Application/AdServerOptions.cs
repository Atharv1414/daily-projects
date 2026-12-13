using System.ComponentModel.DataAnnotations;

namespace AdDecisioning.Application;

/// <summary>Bound from the <c>AdServer</c> configuration section.</summary>
public sealed class AdServerOptions
{
    public const string Section = "AdServer";

    [Required]
    public string ConnectionString { get; set; } = "Data Source=adserver.db";

    /// <summary>Most ad seconds one household sees in any rolling hour (12 minutes by default).</summary>
    [Range(0, 3600)]
    public int MaxAdSecondsPerHour { get; set; } = 720;

    /// <summary>How long a decision holds budget before an unconfirmed impression is released.</summary>
    [Range(5, 3600)]
    public int ReservationTtlSeconds { get; set; } = 300;

    [Range(16, 1_000_000)]
    public int WriteChannelCapacity { get; set; } = 10_000;

    [Range(1, 5000)]
    public int WriteBatchSize { get; set; } = 500;

    [Range(1, 500)]
    public int MaxBeaconsPerCall { get; set; } = 200;

    [Range(1, 600)]
    public int SweepIntervalSeconds { get; set; } = 15;

    /// <summary>How long a request id is remembered so a retried request gets the same break back.</summary>
    [Range(1, 1440)]
    public int RequestReplayMinutes { get; set; } = 10;

    public bool UseShadowPrices { get; set; } = true;

    public bool SeedDemoBook { get; set; } = true;
}
