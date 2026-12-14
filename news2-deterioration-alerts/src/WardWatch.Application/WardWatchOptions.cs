using System.ComponentModel.DataAnnotations;

namespace WardWatch.Application;

public sealed class WardWatchOptions
{
    public const string Section = "WardWatch";

    [Required]
    public string ConnectionString { get; set; } = "Data Source=wardwatch.db";

    /// <summary>Device batches waiting to be scored. When full, devices get 503 + Retry-After and keep their buffer.</summary>
    [Range(1, 100_000)]
    public int IngestBufferCapacity { get; set; } = 1000;

    [Range(1, 5000)]
    public int MaxBatchSize { get; set; } = 500;

    [Range(1, 3600)]
    public int SweepIntervalSeconds { get; set; } = 30;

    /// <summary>Per-subscriber buffer for the ward event stream; a slow screen loses its oldest events, never blocks scoring.</summary>
    [Range(8, 10_000)]
    public int StreamBufferPerSubscriber { get; set; } = 256;

    /// <summary>Local variation: minimum hours between sets when the score is 0 (RCP: 12; many acute wards use 4).</summary>
    [Range(1, 24)]
    public int ZeroScoreIntervalHours { get; set; } = 12;

    public bool TrendAlerts { get; set; } = true;

    public bool SeedDemoWard { get; set; } = true;
}
