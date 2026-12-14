namespace WardWatch.Domain;

public sealed record ParameterScore(Parameter Parameter, int Points);

/// <summary>
/// The result of scoring one set. For a partial set <see cref="Total"/> is a lower bound: the missing parameters
/// could only add points, so a partial set that already triggers is acted on, and one that does not is not trusted.
/// </summary>
public sealed record News2Score(int Total, IReadOnlyList<ParameterScore> Parts, IReadOnlyList<Parameter> Missing, ClinicalRisk Risk)
{
    public bool Complete => Missing.Count == 0;

    public bool SingleRed => Parts.Any(p => p.Points == 3);

    /// <summary>Highest total the set could have if every missing parameter scored its maximum.</summary>
    public int UpperBound => Total + Missing.Sum(News2.MaxPoints);
}

/// <summary>
/// National Early Warning Score 2 (Royal College of Physicians, 2017). Pure functions: the bands below are the
/// published chart, and every boundary is covered by a test.
/// </summary>
public static class News2
{
    public static News2Score Score(Vitals vitals, Spo2Scale scale)
    {
        ArgumentNullException.ThrowIfNull(vitals);
        var parts = new List<ParameterScore>(7);
        var missing = new List<Parameter>();

        Add(Parameter.RespirationRate, vitals.RespirationRate is { } rr ? RespirationRate(rr) : null);
        Add(Parameter.Spo2, vitals.Spo2 is { } s && vitals.OnOxygen is { } o ? Spo2(s, o, scale) : null);
        Add(Parameter.AirOrOxygen, vitals.OnOxygen is { } ox ? (ox ? 2 : 0) : null);
        Add(Parameter.SystolicBp, vitals.SystolicBp is { } bp ? SystolicBp(bp) : null);
        Add(Parameter.Pulse, vitals.Pulse is { } p ? Pulse(p) : null);
        Add(Parameter.Consciousness, vitals.Consciousness is { } c ? (c == Consciousness.Alert ? 0 : 3) : null);
        Add(Parameter.Temperature, vitals.Temperature is { } t ? Temperature(t) : null);

        var total = parts.Sum(x => x.Points);
        var risk = RiskFor(total, parts.Any(x => x.Points == 3));
        return new News2Score(total, parts, missing, risk);

        void Add(Parameter parameter, int? points)
        {
            if (points is { } value)
            {
                parts.Add(new ParameterScore(parameter, value));
            }
            else
            {
                missing.Add(parameter);
            }
        }
    }

    public static ClinicalRisk RiskFor(int total, bool singleRed) => total switch
    {
        >= 7 => ClinicalRisk.High,
        >= 5 => ClinicalRisk.Medium,
        _ when singleRed => ClinicalRisk.LowMedium,
        _ => ClinicalRisk.Low,
    };

    public static int RespirationRate(int rate) => rate switch
    {
        <= 8 => 3,
        <= 11 => 1,
        <= 20 => 0,
        <= 24 => 2,
        _ => 3,
    };

    public static int Spo2(int saturation, bool onOxygen, Spo2Scale scale)
    {
        if (scale == Spo2Scale.Scale1)
        {
            return saturation switch
            {
                <= 91 => 3,
                <= 93 => 2,
                <= 95 => 1,
                _ => 0,
            };
        }

        // Scale 2: low readings score as usual, 88-92% is the target, and high readings only score on oxygen
        // (too much oxygen is the hazard for a patient who retains CO2).
        return saturation switch
        {
            <= 83 => 3,
            <= 85 => 2,
            <= 87 => 1,
            <= 92 => 0,
            _ when !onOxygen => 0,
            <= 94 => 1,
            <= 96 => 2,
            _ => 3,
        };
    }

    public static int SystolicBp(int systolic) => systolic switch
    {
        <= 90 => 3,
        <= 100 => 2,
        <= 110 => 1,
        <= 219 => 0,
        _ => 3,
    };

    public static int Pulse(int rate) => rate switch
    {
        <= 40 => 3,
        <= 50 => 1,
        <= 90 => 0,
        <= 110 => 1,
        <= 130 => 2,
        _ => 3,
    };

    public static int Temperature(decimal celsius) => celsius switch
    {
        <= 35.0m => 3,
        <= 36.0m => 1,
        <= 38.0m => 0,
        <= 39.0m => 1,
        _ => 2,
    };

    public static int MaxPoints(Parameter parameter) => parameter switch
    {
        Parameter.AirOrOxygen => 2,
        _ => 3,
    };
}

/// <summary>Minimum observation frequency by score (RCP chart 2), with the "continuous" band made concrete.</summary>
public sealed record MonitoringPolicy(TimeSpan ZeroScore, TimeSpan LowScore, TimeSpan Urgent, TimeSpan Emergency, double GraceFraction, TimeSpan MinimumGrace)
{
    public static MonitoringPolicy Rcp { get; } = new(
        TimeSpan.FromHours(12),
        TimeSpan.FromHours(4),
        TimeSpan.FromHours(1),
        TimeSpan.FromMinutes(15),
        0.25,
        TimeSpan.FromMinutes(10));

    public TimeSpan IntervalFor(News2Score score)
    {
        ArgumentNullException.ThrowIfNull(score);
        return score.Risk switch
        {
            ClinicalRisk.High => Emergency,
            ClinicalRisk.Medium or ClinicalRisk.LowMedium => Urgent,
            _ when score.Total == 0 && score.Complete => ZeroScore,
            _ => LowScore,
        };
    }

    /// <summary>When a set is late enough to alert: a quarter of the interval, but at least ten minutes.</summary>
    public TimeSpan GraceFor(TimeSpan interval)
    {
        var fraction = TimeSpan.FromTicks((long)(interval.Ticks * GraceFraction));
        return fraction > MinimumGrace ? fraction : MinimumGrace;
    }
}
