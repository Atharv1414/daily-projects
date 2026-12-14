namespace WardWatch.Domain;

public enum DeteriorationPattern
{
    Sepsis,
    Respiratory,
    Bleed,
    Neurological,
}

/// <summary>A simulated admission: baseline physiology, optional deterioration ending in an unplanned critical-care transfer.</summary>
public sealed record SimPatient(
    string Id,
    string Bed,
    DateTimeOffset Admitted,
    DateTimeOffset Leaves,
    bool Copd,
    Vitals Baseline,
    DeteriorationPattern? Pattern,
    DateTimeOffset? Onset,
    DateTimeOffset? Event,
    IReadOnlyList<(DateTimeOffset Start, DateTimeOffset End, Parameter Kind)> Transients);

/// <summary>A policy to compare: engine settings plus whether scale 2 is used for COPD patients.</summary>
public sealed record SimPolicy(string Name, EngineSettings Settings, bool UseScale2);

public sealed record PolicyResult(
    string Policy,
    int Events,
    int Detected,
    double MedianLeadHours,
    double ClinicalAlertsPer100BedDays,
    double FalseAlertShare,
    double SetsPerBedDay,
    int Escalations,
    double BedDays);

/// <summary>
/// A seeded 28-bed acute medical ward. The physiology is synthetic, but the shape is realistic: most patients are
/// stable with brief harmless spikes (pain, a mild fever), about one in eight deteriorates over hours before an
/// unplanned transfer to critical care, and some have COPD with a normal saturation of 88-92%. The same patients are
/// replayed under each policy, and the policy itself decides how often the nurse takes observations.
/// </summary>
public static class WardSimulation
{
    public static readonly DateTimeOffset Start = new(2026, 11, 2, 8, 0, 0, TimeSpan.Zero);

    public static IReadOnlyList<SimPolicy> Policies { get; } =
    [
        new("WardWatch: NEWS2 + rising trend", EngineSettings.Default, true),
        new("WardWatch with a 4-hourly minimum", EngineSettings.Default with
        {
            Monitoring = MonitoringPolicy.Rcp with { ZeroScore = TimeSpan.FromHours(4) },
        }, true),
        new("RCP NEWS2 (aggregate + single red)", EngineSettings.Default with { TrendAlerts = false }, true),
        new("Aggregate >= 5 only", EngineSettings.Default with { TrendAlerts = false, SingleParameterAlerts = false }, true),
        new("Fixed 4-hourly round, aggregate >= 5", EngineSettings.Default with
        {
            TrendAlerts = false,
            SingleParameterAlerts = false,
            Monitoring = MonitoringPolicy.Rcp with
            {
                ZeroScore = TimeSpan.FromHours(4),
                Urgent = TimeSpan.FromHours(4),
                Emergency = TimeSpan.FromHours(4),
            },
        }, true),
        new("WardWatch, but scale 1 for everyone", EngineSettings.Default, false),
    ];

    public static IReadOnlyList<SimPatient> Admissions(int seed, int beds, int days)
    {
        var rng = new Random(seed);
        var end = Start.AddDays(days);
        var patients = new List<SimPatient>();
        var n = 0;
        for (var b = 1; b <= beds; b++)
        {
            var bed = $"B{b}";
            var t = Start.AddHours(rng.NextDouble() * 12);
            while (t < end)
            {
                var stay = TimeSpan.FromHours(36 + (rng.NextDouble() * 150));
                var copd = rng.NextDouble() < 0.12;
                var baseline = new Vitals(
                    RespirationRate: copd ? 19 + rng.Next(0, 3) : 14 + rng.Next(0, 5),
                    Spo2: copd ? 89 + rng.Next(0, 3) : 95 + rng.Next(0, 4),
                    OnOxygen: copd && rng.NextDouble() < 0.6,
                    SystolicBp: 112 + rng.Next(0, 35),
                    Pulse: 64 + rng.Next(0, 24),
                    Consciousness: Consciousness.Alert,
                    Temperature: 36.4m + (rng.Next(0, 7) / 10m));

                DeteriorationPattern? pattern = null;
                DateTimeOffset? onset = null, evt = null;
                var leaves = t + stay;
                if (rng.NextDouble() < 0.13)
                {
                    pattern = (DeteriorationPattern)rng.Next(0, 4);
                    var prodrome = TimeSpan.FromHours(4 + (rng.NextDouble() * 20));
                    evt = t + TimeSpan.FromHours(12 + (rng.NextDouble() * Math.Max(1, stay.TotalHours - 12)));
                    onset = evt - prodrome;
                    leaves = evt.Value;
                }

                var transients = new List<(DateTimeOffset, DateTimeOffset, Parameter)>();
                for (var s = t; s < leaves; s += TimeSpan.FromHours(6))
                {
                    if (rng.NextDouble() < 0.09)
                    {
                        var kind = rng.Next(0, 3) switch { 0 => Parameter.Pulse, 1 => Parameter.Temperature, _ => Parameter.RespirationRate };
                        var from = s + TimeSpan.FromHours(rng.NextDouble() * 6);
                        transients.Add((from, from + TimeSpan.FromHours(1 + (rng.NextDouble() * 3)), kind));
                    }
                }

                patients.Add(new SimPatient($"P{++n:0000}", bed, t, leaves, copd, baseline, pattern, onset, evt, transients));
                t = leaves + TimeSpan.FromHours(1 + (rng.NextDouble() * 5));
            }
        }

        return patients;
    }

    /// <summary>The patient's vital signs at a moment, with measurement noise from the supplied generator.</summary>
    public static Vitals VitalsAt(SimPatient p, DateTimeOffset at, Random rng)
    {
        ArgumentNullException.ThrowIfNull(p);
        ArgumentNullException.ThrowIfNull(rng);
        var b = p.Baseline;
        double rr = b.RespirationRate!.Value, spo2 = b.Spo2!.Value, sbp = b.SystolicBp!.Value, hr = b.Pulse!.Value, temp = (double)b.Temperature!.Value;
        var conscious = Consciousness.Alert;
        var onOxygen = b.OnOxygen!.Value;

        if (p is { Onset: { } onset, Event: { } evt, Pattern: { } pattern } && at > onset)
        {
            var s = Math.Pow(Math.Clamp((at - onset) / (evt - onset), 0, 1), 1.4);
            switch (pattern)
            {
                case DeteriorationPattern.Sepsis:
                    rr += 10 * s; hr += 42 * s; sbp -= 42 * s; temp += 2.0 * s; spo2 -= 3 * s;
                    break;
                case DeteriorationPattern.Respiratory:
                    rr += 13 * s; spo2 -= 9 * s; hr += 22 * s;
                    if (s > 0.55 && !p.Copd)
                    {
                        onOxygen = true;
                        spo2 += 3;
                    }

                    break;
                case DeteriorationPattern.Bleed:
                    hr += 50 * s; sbp -= 50 * s; rr += 6 * s;
                    break;
                case DeteriorationPattern.Neurological:
                    rr += 3 * s; sbp += 30 * s; hr -= 12 * s;
                    if (s > 0.5)
                    {
                        conscious = s > 0.85 ? Consciousness.Voice : Consciousness.NewConfusion;
                    }

                    break;
            }
        }

        foreach (var (start, end, kind) in p.Transients)
        {
            if (at >= start && at < end)
            {
                switch (kind)
                {
                    case Parameter.Pulse: hr += 30; break;
                    case Parameter.Temperature: temp += 1.4; hr += 12; break;
                    default: rr += 7; break;
                }
            }
        }

        rr += Noise(rng, 1.5);
        spo2 += Noise(rng, 1.0);
        hr += Noise(rng, 5);
        sbp += Noise(rng, 8);
        temp += Noise(rng, 0.2);
        return new Vitals(
            (int)Math.Round(Math.Clamp(rr, 4, 60)),
            (int)Math.Round(Math.Clamp(spo2, 70, 100)),
            onOxygen,
            (int)Math.Round(Math.Clamp(sbp, 50, 260)),
            (int)Math.Round(Math.Clamp(hr, 30, 200)),
            conscious,
            Math.Round((decimal)Math.Clamp(temp, 33, 42), 1));
    }

    public static PolicyResult Run(SimPolicy policy, IReadOnlyList<SimPatient> admissions, int seed, int days)
    {
        ArgumentNullException.ThrowIfNull(policy);
        ArgumentNullException.ThrowIfNull(admissions);
        var engine = new WardEngine(policy.Settings);
        var noise = new Random(seed + 1);
        var lateness = new Random(seed + 2);
        var end = Start.AddDays(days);
        var step = TimeSpan.FromMinutes(5);
        var pending = admissions.OrderBy(a => a.Admitted).ToList();
        var active = new Dictionary<string, SimPatient>(StringComparer.Ordinal);
        var takeAt = new Dictionary<string, DateTimeOffset>(StringComparer.Ordinal);
        var raised = new List<(string Patient, DateTimeOffset At)>();
        var sets = 0;
        var escalations = 0;
        var msg = 0;
        var bedMinutes = 0.0;

        for (var now = Start; now < end; now += step)
        {
            while (pending.Count > 0 && pending[0].Admitted <= now)
            {
                var p = pending[0];
                pending.RemoveAt(0);
                engine.Admit(p.Id, "AMU", p.Bed, "XX", p.Copd && policy.UseScale2 ? Spo2Scale.Scale2 : Spo2Scale.Scale1, now);
                active[p.Id] = p;
                takeAt[p.Id] = now + TimeSpan.FromMinutes(lateness.Next(5, 30));
            }

            foreach (var p in active.Values.ToList())
            {
                if (now >= p.Leaves)
                {
                    engine.Discharge(p.Id, "sim", now);
                    active.Remove(p.Id);
                    continue;
                }

                bedMinutes += step.TotalMinutes;
                if (now < takeAt[p.Id])
                {
                    continue;
                }

                var result = engine.Record(new Observation($"m{++msg}", p.Id, now, VitalsAt(p, now, noise), "sim"), now);
                sets++;
                raised.AddRange(result.Events.OfType<AlertChanged>()
                    .Where(e => e.Change is AlertChange.Raised or AlertChange.Upgraded && e.Alert.IsClinical)
                    .Select(e => (p.Id, e.At)));

                // The nurse aims for the due time and is usually a little late, sometimes very late on a busy shift.
                var state = engine.Get(p.Id);
                var late = lateness.NextDouble() < 0.1 ? lateness.Next(30, 90) : lateness.Next(0, 25);
                takeAt[p.Id] = state.NextDueAt + TimeSpan.FromMinutes(late);
            }

            escalations += engine.Tick(now).OfType<AlertChanged>().Count(e => e.Change is AlertChange.Escalated or AlertChange.ReviewMissed && e.Alert.IsClinical);

            // A clinician sees each acknowledged alert promptly in the simulation; what we measure is who gets called and when.
            foreach (var alert in engine.ActiveAlerts().Where(a => a.IsClinical && a.Status == AlertStatus.Open && now - a.RaisedAt >= TimeSpan.FromMinutes(20)).ToList())
            {
                engine.Acknowledge(alert.Id, Responder.MedicalRegistrar, "sim", now);
                engine.Resolve(alert.Id, Responder.MedicalRegistrar, "sim", "Reviewed at the bedside, plan in notes", now);
            }
        }

        var events = admissions.Where(a => a.Event is { } e && e < end).ToList();
        var leads = new List<double>();
        foreach (var p in events)
        {
            var first = raised.Where(r => r.Patient == p.Id && r.At <= p.Event!.Value - TimeSpan.FromMinutes(30) && r.At >= p.Event.Value - TimeSpan.FromHours(24))
                .Select(r => (DateTimeOffset?)r.At).Min();
            if (first is { } f)
            {
                leads.Add((p.Event!.Value - f).TotalHours);
            }
        }

        var byId = admissions.ToDictionary(a => a.Id, StringComparer.Ordinal);
        var falseAlerts = raised.Count(r => byId[r.Patient].Event is not { } e || e - r.At > TimeSpan.FromHours(24) || r.At > e);
        var bedDays = bedMinutes / (60 * 24);
        leads.Sort();
        return new PolicyResult(
            policy.Name,
            events.Count,
            leads.Count,
            leads.Count == 0 ? 0 : leads[leads.Count / 2],
            raised.Count / bedDays * 100,
            raised.Count == 0 ? 0 : (double)falseAlerts / raised.Count,
            sets / bedDays,
            escalations,
            bedDays);
    }

    private static double Noise(Random rng, double sd)
    {
        // Box-Muller: normal noise from two uniforms.
        var u1 = 1.0 - rng.NextDouble();
        var u2 = rng.NextDouble();
        return sd * Math.Sqrt(-2.0 * Math.Log(u1)) * Math.Cos(2.0 * Math.PI * u2);
    }
}
