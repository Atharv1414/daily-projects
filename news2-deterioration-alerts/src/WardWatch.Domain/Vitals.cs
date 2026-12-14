namespace WardWatch.Domain;

/// <summary>ACVPU. "New confusion" scores like V, P and U: any of them is 3 points.</summary>
public enum Consciousness
{
    Alert,
    NewConfusion,
    Voice,
    Pain,
    Unresponsive,
}

/// <summary>SpO2 scale 2 is only for patients with a clinician-confirmed hypercapnic respiratory failure target of 88-92%.</summary>
public enum Spo2Scale
{
    Scale1 = 1,
    Scale2 = 2,
}

public enum Parameter
{
    RespirationRate,
    Spo2,
    AirOrOxygen,
    SystolicBp,
    Pulse,
    Consciousness,
    Temperature,
}

/// <summary>NEWS2 clinical risk bands. Order matters: higher is worse.</summary>
public enum ClinicalRisk
{
    Low = 0,
    LowMedium = 1,
    Medium = 2,
    High = 3,
}

/// <summary>One set of vital signs. Any parameter may be missing (a partial set from a device or a rushed round).</summary>
public sealed record Vitals(
    int? RespirationRate,
    int? Spo2,
    bool? OnOxygen,
    int? SystolicBp,
    int? Pulse,
    Consciousness? Consciousness,
    decimal? Temperature)
{
    public static Vitals Normal { get; } = new(16, 97, false, 125, 72, Domain.Consciousness.Alert, 36.8m);
}

/// <summary>An observation set as recorded: who/what sent it, when it was taken (clinical time) and the values.</summary>
public sealed record Observation(string MessageId, string PatientId, DateTimeOffset TakenAt, Vitals Vitals, string Source)
{
    /// <summary>Stable fingerprint of the clinical content, used to tell a harmless re-send from a conflicting one.</summary>
    public string ContentHash()
    {
        var v = Vitals;
        var text = string.Join(
            '|',
            PatientId,
            TakenAt.UtcTicks,
            v.RespirationRate,
            v.Spo2,
            v.OnOxygen,
            v.SystolicBp,
            v.Pulse,
            v.Consciousness,
            v.Temperature?.ToString("0.0", System.Globalization.CultureInfo.InvariantCulture));
        var bytes = System.Security.Cryptography.SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(text));
        return Convert.ToHexString(bytes, 0, 12);
    }
}

/// <summary>Plausibility limits: values outside these are transcription or sensor errors, not physiology.</summary>
public static class VitalsValidator
{
    public static IReadOnlyList<string> Validate(Vitals vitals)
    {
        ArgumentNullException.ThrowIfNull(vitals);
        var errors = new List<string>();
        Check(errors, "respirationRate", vitals.RespirationRate, 1, 80);
        Check(errors, "spo2", vitals.Spo2, 50, 100);
        Check(errors, "systolicBp", vitals.SystolicBp, 40, 300);
        Check(errors, "pulse", vitals.Pulse, 20, 250);
        if (vitals.Temperature is { } t && (t < 25.0m || t > 45.0m))
        {
            errors.Add("temperature must be between 25.0 and 45.0 °C");
        }

        if (vitals.Temperature is { } t1 && decimal.Round(t1, 1) != t1)
        {
            errors.Add("temperature is recorded to one decimal place");
        }

        if (vitals.Spo2 is not null && vitals.OnOxygen is null)
        {
            errors.Add("onOxygen is required with spo2: the score depends on it");
        }

        if (vitals is { RespirationRate: null, Spo2: null, OnOxygen: null, SystolicBp: null, Pulse: null, Consciousness: null, Temperature: null })
        {
            errors.Add("an observation set needs at least one parameter");
        }

        return errors;
    }

    private static void Check(List<string> errors, string name, int? value, int min, int max)
    {
        if (value is { } v && (v < min || v > max))
        {
            errors.Add($"{name} must be between {min} and {max}");
        }
    }
}
