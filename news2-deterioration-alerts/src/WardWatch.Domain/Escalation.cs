namespace WardWatch.Domain;

/// <summary>The trust's escalation ladder, lowest first. A responder can act on an alert at their tier or below.</summary>
public enum Responder
{
    RegisteredNurse = 0,
    NurseInCharge = 1,
    WardDoctor = 2,
    Outreach = 3,
    MedicalRegistrar = 4,
}

public enum AlertReason
{
    /// <summary>Aggregate score of 5 or more.</summary>
    Score,

    /// <summary>A single parameter scored 3 with an aggregate below 5.</summary>
    SingleParameter,

    /// <summary>Score still "low" but rising quickly against the patient's own recent baseline.</summary>
    RisingTrend,

    /// <summary>The next observation set is late for the patient's current monitoring frequency.</summary>
    OverdueObservations,
}

public enum AlertStatus
{
    Open,
    Acknowledged,
    Resolved,
}

/// <summary>
/// An alert is immutable; every change produces a new value plus a <see cref="WardEvent"/> describing it.
/// <see cref="DueAt"/> is the acknowledgement deadline while open and the bedside-review deadline once acknowledged.
/// </summary>
public sealed record Alert(
    long Id,
    string PatientId,
    AlertReason Reason,
    ClinicalRisk Risk,
    int Score,
    Responder Tier,
    AlertStatus Status,
    DateTimeOffset RaisedAt,
    DateTimeOffset DueAt,
    int Escalations,
    string? AcknowledgedBy,
    string? ResolvedBy,
    string? Note,
    DateTimeOffset? ClosedAt)
{
    public bool IsClinical => Reason != AlertReason.OverdueObservations;

    public bool IsActive => Status != AlertStatus.Resolved;
}

/// <summary>One rung of the response for a risk band: who is called first and how long they have to respond.</summary>
public sealed record ResponseRule(Responder FirstCall, TimeSpan AcknowledgeWithin, TimeSpan ReviewWithin, Responder MinimumToResolve);

/// <summary>
/// Local escalation policy. The RCP chart says what response each band needs; who provides it and how fast is a
/// trust decision, so it lives in configuration and these defaults are a typical acute medical ward.
/// </summary>
public sealed record EscalationPolicy(
    ResponseRule Trend,
    ResponseRule SingleParameter,
    ResponseRule Medium,
    ResponseRule High,
    ResponseRule Overdue,
    int TrendRise,
    TimeSpan TrendWindow)
{
    public static EscalationPolicy Default { get; } = new(
        Trend: new(Responder.NurseInCharge, TimeSpan.FromMinutes(30), TimeSpan.FromMinutes(60), Responder.NurseInCharge),
        SingleParameter: new(Responder.NurseInCharge, TimeSpan.FromMinutes(30), TimeSpan.FromMinutes(60), Responder.WardDoctor),
        Medium: new(Responder.WardDoctor, TimeSpan.FromMinutes(30), TimeSpan.FromMinutes(60), Responder.WardDoctor),
        High: new(Responder.Outreach, TimeSpan.FromMinutes(10), TimeSpan.FromMinutes(30), Responder.Outreach),
        Overdue: new(Responder.RegisteredNurse, TimeSpan.FromMinutes(15), TimeSpan.FromMinutes(30), Responder.RegisteredNurse),
        TrendRise: 3,
        TrendWindow: TimeSpan.FromHours(12));

    public ResponseRule RuleFor(AlertReason reason, ClinicalRisk risk) => reason switch
    {
        AlertReason.OverdueObservations => Overdue,
        AlertReason.RisingTrend => Trend,
        _ => risk switch
        {
            ClinicalRisk.High => High,
            ClinicalRisk.Medium => Medium,
            _ => SingleParameter,
        },
    };

    /// <summary>Which clinical alert (if any) a newly current score calls for.</summary>
    public static AlertReason? ReasonFor(News2Score score)
    {
        ArgumentNullException.ThrowIfNull(score);
        return score.Risk switch
        {
            ClinicalRisk.High or ClinicalRisk.Medium => AlertReason.Score,
            ClinicalRisk.LowMedium => AlertReason.SingleParameter,
            _ => null,
        };
    }
}
