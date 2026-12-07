using System.ComponentModel.DataAnnotations;

namespace SmartCharging.Application;

/// <summary>Settings bound from the <c>Charging</c> configuration section.</summary>
public sealed class ChargingOptions
{
    public const string Section = "Charging";

    [Required]
    public string ConnectionString { get; set; } = "Data Source=charging.db";

    /// <summary>Half-hour slots planned ahead on every run (48 = one day).</summary>
    [Range(2, 336)]
    public int HorizonSlots { get; set; } = 48;

    /// <summary>Strategy used by the background re-planner.</summary>
    [Required]
    public string DefaultStrategy { get; set; } = "optimal";

    /// <summary>Shadow price of carbon added to the tariff when optimising (pence per kg CO2).</summary>
    [Range(0, 100)]
    public decimal CarbonPencePerKg { get; set; } = 2m;

    /// <summary>Re-plan requests for a site arriving within this window are merged into one run.</summary>
    [Range(0, 60_000)]
    public int ReplanDebounceMilliseconds { get; set; } = 250;

    /// <summary>A plan older than this is not trusted: chargers fall back to their safe limit.</summary>
    [Range(1, 1_440)]
    public int PlanStaleAfterMinutes { get; set; } = 45;

    /// <summary>Seed for the synthetic tariff, carbon and base-load forecasts.</summary>
    public int ForecastSeed { get; set; } = 7;
}
