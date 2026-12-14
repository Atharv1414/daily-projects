using WardWatch.Domain;

namespace WardWatch.Application.Services;

/// <summary>Seeds "AMU-7", a fictional acute medical unit, so a fresh start has something to look at.</summary>
public static class DemoWard
{
    public const string Ward = "AMU-7";

    public static async Task SeedAsync(WardService ward, TimeProvider clock, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(ward);
        ArgumentNullException.ThrowIfNull(clock);
        var now = clock.GetUtcNow();
        (string Id, string Bed, string Initials, Spo2Scale Scale, Vitals Vitals)[] patients =
        [
            ("RX1-0001", "B1", "MA", Spo2Scale.Scale1, Vitals.Normal),
            ("RX1-0002", "B2", "JT", Spo2Scale.Scale2, new Vitals(20, 90, true, 128, 84, Consciousness.Alert, 36.9m)),
            ("RX1-0003", "B3", "OK", Spo2Scale.Scale1, new Vitals(24, 93, false, 104, 112, Consciousness.Alert, 38.4m)),
            ("RX1-0004", "B4", "SP", Spo2Scale.Scale1, new Vitals(18, 96, false, 132, 76, Consciousness.NewConfusion, 36.6m)),
            ("RX1-0005", "B5", "DW", Spo2Scale.Scale1, new Vitals(29, 89, true, 88, 128, Consciousness.Alert, 39.3m)),
            ("RX1-0006", "B6", "HL", Spo2Scale.Scale1, new Vitals(16, 97, false, 141, 68, Consciousness.Alert, 36.5m)),
        ];
        foreach (var p in patients)
        {
            await ward.AdmitAsync(new AdmitRequest(p.Id, Ward, p.Bed, p.Initials, p.Scale), ct);
            await ward.RecordAsync(new Observation($"seed-{p.Id}", p.Id, now, p.Vitals, "demo-seed"), ct);
        }
    }
}
