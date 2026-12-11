using System.ComponentModel.DataAnnotations;

namespace Timetabling.Application;

/// <summary>Settings bound from the <c>Timetabling</c> configuration section and validated at start-up.</summary>
public sealed class TimetablingOptions
{
    public const string Section = "Timetabling";

    [Required]
    public string ConnectionString { get; set; } = "Data Source=timetabling.db";

    /// <summary>Queued solves beyond this are refused with 503 rather than piling up (back-pressure).</summary>
    [Range(1, 1000)]
    public int QueueCapacity { get; set; } = 16;

    [Range(0, 50_000_000)]
    public long DefaultIterations { get; set; } = 2_000_000;

    [Range(0, 50_000_000)]
    public long MaxIterations { get; set; } = 20_000_000;

    [Range(1, 3600)]
    public int TimeLimitSeconds { get; set; } = 120;

    /// <summary>How often a running job writes its progress back (in solver iterations).</summary>
    [Range(1_000, 10_000_000)]
    public int ProgressEvery { get; set; } = 100_000;

    public bool SeedDemoSchool { get; set; } = true;
}
