namespace WardWatch.Domain;

public enum AlertChange
{
    Raised,
    Upgraded,
    Escalated,
    Acknowledged,
    ReviewMissed,
    Resolved,
}

/// <summary>Everything the engine decides is reported as events: the application persists them and streams them to wards.</summary>
public abstract record WardEvent(DateTimeOffset At, string PatientId, string Ward);

public sealed record ObservationScored(DateTimeOffset At, string PatientId, string Ward, Observation Observation, News2Score Score, bool Current)
    : WardEvent(At, PatientId, Ward);

public sealed record AlertChanged(DateTimeOffset At, string PatientId, string Ward, Alert Alert, AlertChange Change, string Detail)
    : WardEvent(At, PatientId, Ward);

public sealed record ScaleChanged(DateTimeOffset At, string PatientId, string Ward, Spo2Scale Scale, string ChangedBy)
    : WardEvent(At, PatientId, Ward);

public enum RecordStatus
{
    /// <summary>Newest set for the patient: it is now the current score and may change alerts.</summary>
    Accepted,

    /// <summary>Taken before the current set (a late upload). Kept in the chart and the trend, never alerts.</summary>
    Late,

    /// <summary>Same message id and content as one already recorded: nothing happens.</summary>
    Duplicate,

    /// <summary>Same message id, different content: refused so a device bug cannot rewrite the chart.</summary>
    Conflict,

    Rejected,
    UnknownPatient,
}

public sealed record RecordResult(RecordStatus Status, News2Score? Score, IReadOnlyList<string> Errors, IReadOnlyList<WardEvent> Events)
{
    public static RecordResult Fail(RecordStatus status, params string[] errors) => new(status, null, errors, []);
}

public sealed record EngineSettings(
    MonitoringPolicy Monitoring,
    EscalationPolicy Escalation,
    bool SingleParameterAlerts,
    bool TrendAlerts,
    TimeSpan MaxClockSkew,
    TimeSpan MaxBackdate)
{
    public static EngineSettings Default { get; } = new(MonitoringPolicy.Rcp, EscalationPolicy.Default, true, true, TimeSpan.FromMinutes(2), TimeSpan.FromHours(24));
}

public enum DomainErrorKind
{
    NotFound,
    Conflict,
    Forbidden,
    Invalid,
}

public sealed class DomainException(DomainErrorKind kind, string message) : Exception(message)
{
    public DomainErrorKind Kind { get; } = kind;
}

/// <summary>A patient as the engine sees them. Mutable, but only the engine holds a reference.</summary>
public sealed class PatientState(string id, string ward, string bed, string initials, Spo2Scale scale, DateTimeOffset admittedAt)
{
    public string Id { get; } = id;

    public string Ward { get; } = ward;

    public string Bed { get; } = bed;

    public string Initials { get; } = initials;

    public DateTimeOffset AdmittedAt { get; } = admittedAt;

    public Spo2Scale Scale { get; set; } = scale;

    public Observation? Latest { get; set; }

    public News2Score? LatestScore { get; set; }

    /// <summary>When the next complete set is due. Starts at admission: a new patient needs a set straight away.</summary>
    public DateTimeOffset NextDueAt { get; set; } = admittedAt;

    public Alert? Clinical { get; set; }

    public Alert? Overdue { get; set; }

    /// <summary>Recent scores (taken time, total, complete) inside the trend window, in time order.</summary>
    public List<(DateTimeOffset TakenAt, int Total, bool Complete)> History { get; } = [];
}

public sealed record BoardRow(
    string PatientId,
    string Bed,
    string Initials,
    Spo2Scale Scale,
    int? Score,
    ClinicalRisk? Risk,
    bool CompleteSet,
    DateTimeOffset? LastTakenAt,
    DateTimeOffset NextDueAt,
    bool Overdue,
    IReadOnlyList<Alert> Alerts);

/// <summary>
/// The ward's decision core: scores observations, keeps each patient's monitoring schedule and runs the alert state
/// machine. It is deterministic (time is always passed in) and single-threaded: the application serialises calls.
/// </summary>
public sealed class WardEngine(EngineSettings settings)
{
    private readonly Dictionary<string, PatientState> _patients = new(StringComparer.Ordinal);
    private readonly Dictionary<string, (string Hash, DateTimeOffset TakenAt)> _seen = new(StringComparer.Ordinal);
    private long _nextAlertId = 1;

    public EngineSettings Settings { get; } = settings;

    public IReadOnlyCollection<PatientState> Patients => _patients.Values;

    public PatientState Admit(string patientId, string ward, string bed, string initials, Spo2Scale scale, DateTimeOffset now)
    {
        if (_patients.ContainsKey(patientId))
        {
            throw new DomainException(DomainErrorKind.Conflict, $"Patient {patientId} is already on a ward.");
        }

        if (_patients.Values.Any(p => p.Ward == ward && p.Bed == bed))
        {
            throw new DomainException(DomainErrorKind.Conflict, $"Bed {bed} on {ward} is occupied.");
        }

        var patient = new PatientState(patientId, ward, bed, initials, scale, now);
        _patients.Add(patientId, patient);
        return patient;
    }

    /// <summary>Puts back a patient loaded from storage (restart). Alerts keep their ids.</summary>
    public void Restore(PatientState patient, IEnumerable<(string MessageId, string Hash, DateTimeOffset TakenAt)> seen)
    {
        ArgumentNullException.ThrowIfNull(patient);
        ArgumentNullException.ThrowIfNull(seen);
        _patients[patient.Id] = patient;
        foreach (var (id, hash, takenAt) in seen)
        {
            _seen[id] = (hash, takenAt);
        }

        var maxId = new[] { patient.Clinical?.Id ?? 0, patient.Overdue?.Id ?? 0 }.Max();
        _nextAlertId = Math.Max(_nextAlertId, maxId + 1);
    }

    public void ReserveAlertIds(long highestUsed) => _nextAlertId = Math.Max(_nextAlertId, highestUsed + 1);

    public PatientState Get(string patientId) =>
        _patients.TryGetValue(patientId, out var p) ? p : throw new DomainException(DomainErrorKind.NotFound, $"No patient {patientId} on a ward.");

    public IReadOnlyList<WardEvent> Discharge(string patientId, string by, DateTimeOffset now)
    {
        var patient = Get(patientId);
        var events = new List<WardEvent>();
        foreach (var alert in new[] { patient.Clinical, patient.Overdue }.OfType<Alert>().Where(a => a.IsActive))
        {
            var closed = alert with { Status = AlertStatus.Resolved, ResolvedBy = by, Note = "Patient discharged", ClosedAt = now };
            events.Add(new AlertChanged(now, patient.Id, patient.Ward, closed, AlertChange.Resolved, "discharged"));
        }

        _patients.Remove(patientId);
        return events;
    }

    public RecordResult Record(Observation observation, DateTimeOffset now)
    {
        ArgumentNullException.ThrowIfNull(observation);
        if (!_patients.TryGetValue(observation.PatientId, out var patient))
        {
            return RecordResult.Fail(RecordStatus.UnknownPatient, $"No patient {observation.PatientId} on a ward.");
        }

        var hash = observation.ContentHash();
        if (_seen.TryGetValue(observation.MessageId, out var earlier))
        {
            return earlier.Hash == hash
                ? RecordResult.Fail(RecordStatus.Duplicate)
                : RecordResult.Fail(RecordStatus.Conflict, $"Message {observation.MessageId} was already recorded with different values.");
        }

        var errors = VitalsValidator.Validate(observation.Vitals).ToList();
        if (observation.TakenAt > now + Settings.MaxClockSkew)
        {
            errors.Add("takenAt is in the future");
        }

        if (observation.TakenAt < now - Settings.MaxBackdate)
        {
            errors.Add($"takenAt is more than {Settings.MaxBackdate.TotalHours:0} hours old: enter it as a retrospective note instead");
        }

        if (observation.TakenAt < patient.AdmittedAt - Settings.MaxClockSkew)
        {
            errors.Add("takenAt is before the patient was admitted to this ward");
        }

        if (errors.Count > 0)
        {
            return new RecordResult(RecordStatus.Rejected, null, errors, []);
        }

        _seen[observation.MessageId] = (hash, observation.TakenAt);
        var score = News2.Score(observation.Vitals, patient.Scale);
        AddHistory(patient, observation.TakenAt, score);

        if (patient.Latest is { } latest && observation.TakenAt <= latest.TakenAt)
        {
            return new RecordResult(
                RecordStatus.Late,
                score,
                [],
                [new ObservationScored(now, patient.Id, patient.Ward, observation, score, Current: false)]);
        }

        var events = new List<WardEvent> { new ObservationScored(now, patient.Id, patient.Ward, observation, score, Current: true) };
        patient.Latest = observation;
        patient.LatestScore = score;
        UpdateSchedule(patient, observation.TakenAt, score);

        if (score.Complete && patient.Overdue is { IsActive: true } overdue)
        {
            patient.Overdue = overdue with { Status = AlertStatus.Resolved, ResolvedBy = "system", Note = "Observations recorded", ClosedAt = now };
            events.Add(new AlertChanged(now, patient.Id, patient.Ward, patient.Overdue, AlertChange.Resolved, "observations recorded"));
        }

        Evaluate(patient, score, observation.TakenAt, now, events);
        return new RecordResult(RecordStatus.Accepted, score, [], events);
    }

    public IReadOnlyList<WardEvent> SetScale(string patientId, Spo2Scale scale, Responder role, string by, DateTimeOffset now)
    {
        var patient = Get(patientId);
        if (role < Responder.WardDoctor)
        {
            throw new DomainException(DomainErrorKind.Forbidden, "Only a doctor can prescribe SpO2 scale 2 or take a patient off it.");
        }

        if (patient.Scale == scale)
        {
            return [];
        }

        patient.Scale = scale;
        var events = new List<WardEvent> { new ScaleChanged(now, patient.Id, patient.Ward, scale, by) };
        if (patient.Latest is { } latest)
        {
            var score = News2.Score(latest.Vitals, scale);
            patient.LatestScore = score;
            UpdateSchedule(patient, latest.TakenAt, score);
            Evaluate(patient, score, latest.TakenAt, now, events);
        }

        return events;
    }

    public AlertChanged Acknowledge(long alertId, Responder role, string by, DateTimeOffset now)
    {
        var (patient, alert) = FindAlert(alertId);
        if (alert.Status == AlertStatus.Resolved)
        {
            throw new DomainException(DomainErrorKind.Conflict, $"Alert {alertId} is already resolved.");
        }

        if (alert.Status == AlertStatus.Acknowledged)
        {
            throw new DomainException(DomainErrorKind.Conflict, $"Alert {alertId} was already acknowledged by {alert.AcknowledgedBy}.");
        }

        if (role < alert.Tier)
        {
            throw new DomainException(DomainErrorKind.Forbidden, $"Alert {alertId} is with {alert.Tier}: a {role} cannot acknowledge it.");
        }

        var rule = Settings.Escalation.RuleFor(alert.Reason, alert.Risk);
        var updated = alert with { Status = AlertStatus.Acknowledged, AcknowledgedBy = by, DueAt = now + rule.ReviewWithin };
        Store(patient, updated);
        return new AlertChanged(now, patient.Id, patient.Ward, updated, AlertChange.Acknowledged, $"by {by} ({role})");
    }

    public AlertChanged Resolve(long alertId, Responder role, string by, string note, DateTimeOffset now)
    {
        var (patient, alert) = FindAlert(alertId);
        if (alert.Status == AlertStatus.Resolved)
        {
            throw new DomainException(DomainErrorKind.Conflict, $"Alert {alertId} is already resolved.");
        }

        if (string.IsNullOrWhiteSpace(note) || note.Trim().Length < 10)
        {
            throw new DomainException(DomainErrorKind.Invalid, "Resolving an alert needs a review note of at least 10 characters.");
        }

        var rule = Settings.Escalation.RuleFor(alert.Reason, alert.Risk);
        if (role < rule.MinimumToResolve)
        {
            throw new DomainException(DomainErrorKind.Forbidden, $"A {alert.Risk} {alert.Reason} alert needs at least a {rule.MinimumToResolve} to resolve it.");
        }

        if (alert.IsClinical && alert.Status != AlertStatus.Acknowledged)
        {
            throw new DomainException(DomainErrorKind.Conflict, "A clinical alert must be acknowledged (someone has seen the patient) before it is resolved.");
        }

        var resolved = alert with { Status = AlertStatus.Resolved, ResolvedBy = by, Note = note.Trim(), ClosedAt = now };
        Store(patient, resolved);
        if (!alert.IsClinical)
        {
            // e.g. "off the ward for CT": the next set is due within the urgent interval, not immediately.
            patient.NextDueAt = now + Settings.Monitoring.Urgent;
        }

        return new AlertChanged(now, patient.Id, patient.Ward, resolved, AlertChange.Resolved, $"by {by}: {resolved.Note}");
    }

    /// <summary>Runs the clocks: unacknowledged alerts climb the ladder, missed reviews re-open, late sets raise alerts.</summary>
    public IReadOnlyList<WardEvent> Tick(DateTimeOffset now)
    {
        var events = new List<WardEvent>();
        foreach (var patient in _patients.Values.OrderBy(p => p.Id, StringComparer.Ordinal))
        {
            if (patient.Clinical is { IsActive: true } clinical && now >= clinical.DueAt)
            {
                Escalate(patient, clinical, now, events, Responder.MedicalRegistrar);
            }

            if (patient.Overdue is { IsActive: true } overdue && now >= overdue.DueAt)
            {
                Escalate(patient, overdue, now, events, Responder.NurseInCharge);
            }

            var interval = patient.LatestScore is null ? Settings.Monitoring.Urgent : Settings.Monitoring.IntervalFor(patient.LatestScore);
            var lateAt = patient.NextDueAt + Settings.Monitoring.GraceFor(interval);
            if (now >= lateAt && patient.Overdue is not { IsActive: true })
            {
                var rule = Settings.Escalation.Overdue;
                var alert = NewAlert(patient, AlertReason.OverdueObservations, patient.LatestScore?.Risk ?? ClinicalRisk.Low, patient.LatestScore?.Total ?? 0, rule, now);
                patient.Overdue = alert;
                var minutes = (int)(now - patient.NextDueAt).TotalMinutes;
                events.Add(new AlertChanged(now, patient.Id, patient.Ward, alert, AlertChange.Raised, $"observations {minutes} min overdue"));
            }
        }

        return events;
    }

    public IReadOnlyList<BoardRow> Board(string ward, DateTimeOffset now) =>
        _patients.Values
            .Where(p => p.Ward == ward)
            .Select(p => new BoardRow(
                p.Id,
                p.Bed,
                p.Initials,
                p.Scale,
                p.LatestScore?.Total,
                p.LatestScore?.Risk,
                p.LatestScore?.Complete ?? false,
                p.Latest?.TakenAt,
                p.NextDueAt,
                now > p.NextDueAt,
                new[] { p.Clinical, p.Overdue }.OfType<Alert>().Where(a => a.IsActive).ToList()))
            .OrderByDescending(r => r.Alerts.Where(a => a.IsClinical).Select(a => (int)a.Risk + 1).DefaultIfEmpty(0).Max())
            .ThenByDescending(r => (int?)r.Risk ?? -1)
            .ThenByDescending(r => r.Score ?? -1)
            .ThenByDescending(r => r.Overdue)
            .ThenBy(r => r.Bed, BedComparer.Instance)
            .ToList();

    public IEnumerable<Alert> ActiveAlerts() =>
        _patients.Values.SelectMany(p => new[] { p.Clinical, p.Overdue }).OfType<Alert>().Where(a => a.IsActive);

    private void Evaluate(PatientState patient, News2Score score, DateTimeOffset takenAt, DateTimeOffset now, List<WardEvent> events)
    {
        var reason = EscalationPolicy.ReasonFor(score);
        if (reason == AlertReason.SingleParameter && !Settings.SingleParameterAlerts)
        {
            reason = null;
        }

        if (reason is null && Settings.TrendAlerts && score.Complete && RisingTrend(patient, score, takenAt))
        {
            reason = AlertReason.RisingTrend;
        }

        if (reason is not { } why)
        {
            if (patient.Clinical is { IsActive: true } open && open.Score != score.Total)
            {
                // Improving scores never cancel an alert on their own: a person has to close it with a note.
                Store(patient, open with { Score = score.Total });
            }

            return;
        }

        var rule = Settings.Escalation.RuleFor(why, score.Risk);
        if (patient.Clinical is { IsActive: true } existing)
        {
            if (Rank(why, score.Risk) > Rank(existing.Reason, existing.Risk))
            {
                var tier = existing.Tier > rule.FirstCall ? existing.Tier : rule.FirstCall;
                var upgraded = existing with
                {
                    Reason = why,
                    Risk = score.Risk,
                    Score = score.Total,
                    Tier = tier,
                    Status = AlertStatus.Open,
                    DueAt = now + rule.AcknowledgeWithin,
                };
                Store(patient, upgraded);
                events.Add(new AlertChanged(now, patient.Id, patient.Ward, upgraded, AlertChange.Upgraded, $"{existing.Risk} -> {score.Risk}, score {score.Total}"));
            }
            else if (existing.Score != score.Total)
            {
                Store(patient, existing with { Score = score.Total });
            }

            return;
        }

        var alert = NewAlert(patient, why, score.Risk, score.Total, rule, now);
        patient.Clinical = alert;
        var detail = why == AlertReason.RisingTrend ? $"score {score.Total}, up {Settings.Escalation.TrendRise}+ in {Settings.Escalation.TrendWindow.TotalHours:0}h" : $"score {score.Total}";
        events.Add(new AlertChanged(now, patient.Id, patient.Ward, alert, AlertChange.Raised, detail));
    }

    private bool RisingTrend(PatientState patient, News2Score score, DateTimeOffset takenAt)
    {
        var from = takenAt - Settings.Escalation.TrendWindow;
        var baseline = patient.History
            .Where(h => h.Complete && h.TakenAt >= from && h.TakenAt < takenAt)
            .Select(h => (int?)h.Total)
            .Min();
        return baseline is { } b && score.Total - b >= Settings.Escalation.TrendRise;
    }

    private void Escalate(PatientState patient, Alert alert, DateTimeOffset now, List<WardEvent> events, Responder ceiling)
    {
        var rule = Settings.Escalation.RuleFor(alert.Reason, alert.Risk);
        var reviewMissed = alert.Status == AlertStatus.Acknowledged;
        var tier = alert.Tier < ceiling ? alert.Tier + 1 : alert.Tier;
        var updated = alert with
        {
            Tier = tier,
            Status = AlertStatus.Open,
            Escalations = alert.Escalations + 1,
            DueAt = now + rule.AcknowledgeWithin,
        };
        Store(patient, updated);
        var change = reviewMissed ? AlertChange.ReviewMissed : AlertChange.Escalated;
        var detail = tier == alert.Tier ? $"re-notified {tier} (top of ladder)" : $"{alert.Tier} -> {tier}";
        events.Add(new AlertChanged(now, patient.Id, patient.Ward, updated, change, detail));
    }

    private void UpdateSchedule(PatientState patient, DateTimeOffset takenAt, News2Score score)
    {
        var due = takenAt + Settings.Monitoring.IntervalFor(score);
        if (score.Complete)
        {
            patient.NextDueAt = due;
        }
        else if (score.Total > 0 && due < patient.NextDueAt)
        {
            // A partial set never satisfies the schedule, but if it already scores points it can bring the next set forward.
            patient.NextDueAt = due;
        }
    }

    private void AddHistory(PatientState patient, DateTimeOffset takenAt, News2Score score)
    {
        var entry = (takenAt, score.Total, score.Complete);
        var index = patient.History.FindIndex(h => h.TakenAt > takenAt);
        if (index < 0)
        {
            patient.History.Add(entry);
        }
        else
        {
            patient.History.Insert(index, entry);
        }

        var cutoff = (patient.Latest?.TakenAt ?? takenAt) - Settings.Escalation.TrendWindow - TimeSpan.FromHours(1);
        patient.History.RemoveAll(h => h.TakenAt < cutoff);
    }

    private Alert NewAlert(PatientState patient, AlertReason reason, ClinicalRisk risk, int score, ResponseRule rule, DateTimeOffset now) =>
        new(_nextAlertId++, patient.Id, reason, risk, score, rule.FirstCall, AlertStatus.Open, now, now + rule.AcknowledgeWithin, 0, null, null, null, null);

    private (PatientState Patient, Alert Alert) FindAlert(long alertId)
    {
        foreach (var patient in _patients.Values)
        {
            if (patient.Clinical?.Id == alertId)
            {
                return (patient, patient.Clinical);
            }

            if (patient.Overdue?.Id == alertId)
            {
                return (patient, patient.Overdue);
            }
        }

        throw new DomainException(DomainErrorKind.NotFound, $"No current alert {alertId}.");
    }

    private static void Store(PatientState patient, Alert alert)
    {
        if (alert.IsClinical)
        {
            patient.Clinical = alert;
        }
        else
        {
            patient.Overdue = alert;
        }
    }

    private static int Rank(AlertReason reason, ClinicalRisk risk) => ((int)risk * 10) + (reason == AlertReason.RisingTrend ? 0 : 1);
}

/// <summary>Sorts "B2" before "B10".</summary>
public sealed class BedComparer : IComparer<string>
{
    public static BedComparer Instance { get; } = new();

    public int Compare(string? x, string? y)
    {
        var (px, nx) = Split(x ?? string.Empty);
        var (py, ny) = Split(y ?? string.Empty);
        var c = string.CompareOrdinal(px, py);
        return c != 0 ? c : nx.CompareTo(ny);
    }

    private static (string Prefix, int Number) Split(string bed)
    {
        var i = bed.Length;
        while (i > 0 && char.IsAsciiDigit(bed[i - 1]))
        {
            i--;
        }

        return (bed[..i], i < bed.Length ? int.Parse(bed.AsSpan(i), System.Globalization.CultureInfo.InvariantCulture) : 0);
    }
}
