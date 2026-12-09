using System.ComponentModel.DataAnnotations;

namespace Mrp.Application;

/// <summary>Settings bound from the <c>Mrp</c> configuration section.</summary>
public sealed class MrpOptions
{
    public const string Section = "Mrp";

    [Required]
    public string ConnectionString { get; set; } = "Data Source=mrp.db";

    /// <summary>First day of the horizon. Defaults to the demo data's start so results are reproducible.</summary>
    public DateOnly PlanningStart { get; set; } = new(2026, 12, 7);

    [Range(1, 104)]
    public int HorizonWeeks { get; set; } = 26;

    [Range(0, 26)]
    public int RescheduleInWeeks { get; set; } = 4;

    [Range(0, 26)]
    public int RescheduleOutDampingWeeks { get; set; }

    public bool ForecastConsumption { get; set; } = true;

    /// <summary>Load Forgeworth Pumps into an empty database on start-up.</summary>
    public bool SeedDemoData { get; set; } = true;

    [Range(1, 500)]
    public int MaxPageSize { get; set; } = 200;
}
