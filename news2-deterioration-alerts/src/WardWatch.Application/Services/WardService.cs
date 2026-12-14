using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using WardWatch.Application.Persistence;
using WardWatch.Domain;

namespace WardWatch.Application.Services;

public sealed record AdmitRequest(string PatientId, string Ward, string Bed, string Initials, Spo2Scale Scale = Spo2Scale.Scale1);

public sealed record ItemOutcome(string MessageId, RecordStatus Status, int? Score, ClinicalRisk? Risk, IReadOnlyList<string> Errors);

/// <summary>
/// The application's only way into the engine. Every operation runs under one async lock: engine change, then the
/// database transaction, then the live stream. If the database write fails the engine is rebuilt from the database,
/// so memory can never claim an alert that was not saved.
/// </summary>
public sealed partial class WardService(
    WardStore store,
    EventHub hub,
    TimeProvider clock,
    IOptions<WardWatchOptions> options,
    ILogger<WardService> logger) : IDisposable
{
    private readonly SemaphoreSlim _gate = new(1, 1);
    private WardEngine _engine = NewEngine(options.Value);

    public static EngineSettings SettingsFrom(WardWatchOptions o)
    {
        ArgumentNullException.ThrowIfNull(o);
        return EngineSettings.Default with
        {
            TrendAlerts = o.TrendAlerts,
            Monitoring = MonitoringPolicy.Rcp with { ZeroScore = TimeSpan.FromHours(o.ZeroScoreIntervalHours) },
        };
    }

    public async Task LoadAsync(CancellationToken ct = default)
    {
        await _gate.WaitAsync(ct);
        try
        {
            await ReloadAsync(ct);
        }
        finally
        {
            _gate.Release();
        }
    }

    public Task<PatientState> AdmitAsync(AdmitRequest request, CancellationToken ct = default) =>
        Locked(
            async () =>
            {
                ArgumentNullException.ThrowIfNull(request);
                var errors = new List<string>();
                if (string.IsNullOrWhiteSpace(request.PatientId) || request.PatientId.Length > 40)
                {
                    errors.Add("patientId is required (max 40 characters)");
                }

                if (string.IsNullOrWhiteSpace(request.Ward) || string.IsNullOrWhiteSpace(request.Bed))
                {
                    errors.Add("ward and bed are required");
                }

                if (request.Initials is not { Length: >= 1 and <= 4 } || !request.Initials.All(char.IsAsciiLetterUpper))
                {
                    errors.Add("initials are 1-4 capital letters (the board shows no names)");
                }

                if (errors.Count > 0)
                {
                    throw new ValidationException("Invalid admission.", errors);
                }

                var patient = _engine.Admit(request.PatientId, request.Ward, request.Bed, request.Initials, request.Scale, clock.GetUtcNow());
                await store.AdmitAsync(patient, ct);
                return patient;
            },
            ct);

    public async Task<ItemOutcome> RecordAsync(Observation observation, CancellationToken ct = default)
    {
        var outcomes = await RecordBatchAsync([observation], ct);
        return outcomes[0];
    }

    /// <summary>Scores a batch in order. Each accepted set is saved with its alert changes; rejects are reported, not thrown.</summary>
    public Task<IReadOnlyList<ItemOutcome>> RecordBatchAsync(IReadOnlyList<Observation> batch, CancellationToken ct = default) =>
        Locked(
            async () =>
            {
                ArgumentNullException.ThrowIfNull(batch);
                var outcomes = new List<ItemOutcome>(batch.Count);
                var events = new List<WardEvent>();
                var touched = new List<PatientState>();
                var now = clock.GetUtcNow();
                foreach (var observation in batch)
                {
                    var result = _engine.Record(observation, now);

                    // The engine remembers recent message ids; an older re-send is caught by the primary key instead.
                    if (result.Status is RecordStatus.Rejected && await store.MessageExistsAsync(observation.MessageId, ct))
                    {
                        result = RecordResult.Fail(RecordStatus.Duplicate);
                    }

                    outcomes.Add(new ItemOutcome(observation.MessageId, result.Status, result.Score?.Total, result.Score?.Risk, result.Errors));
                    events.AddRange(result.Events);
                    if (result.Status is RecordStatus.Accepted or RecordStatus.Late)
                    {
                        touched.Add(_engine.Get(observation.PatientId));
                    }
                }

                await SaveAsync(events, touched, ct: ct);
                foreach (var e in events.OfType<AlertChanged>())
                {
                    LogAlert(logger, e.Alert.Id, e.PatientId, e.Change, e.Alert.Tier, e.Detail);
                }

                return (IReadOnlyList<ItemOutcome>)outcomes;
            },
            ct);

    public Task<AlertChanged> AcknowledgeAsync(long alertId, Responder role, string by, CancellationToken ct = default) =>
        Locked(
            async () =>
            {
                var e = _engine.Acknowledge(alertId, role, by, clock.GetUtcNow());
                await SaveAsync([e], [], ct: ct);
                return e;
            },
            ct);

    public Task<AlertChanged> ResolveAsync(long alertId, Responder role, string by, string note, CancellationToken ct = default) =>
        Locked(
            async () =>
            {
                var e = _engine.Resolve(alertId, role, by, note, clock.GetUtcNow());
                await SaveAsync([e], [_engine.Get(e.PatientId)], ct: ct);
                return e;
            },
            ct);

    public Task<IReadOnlyList<WardEvent>> SetScaleAsync(string patientId, Spo2Scale scale, Responder role, string by, CancellationToken ct = default) =>
        Locked(
            async () =>
            {
                var events = _engine.SetScale(patientId, scale, role, by, clock.GetUtcNow());
                await SaveAsync(events, [_engine.Get(patientId)], ct: ct);
                return events;
            },
            ct);

    public Task<IReadOnlyList<WardEvent>> DischargeAsync(string patientId, Responder role, string by, CancellationToken ct = default) =>
        Locked(
            async () =>
            {
                if (role < Responder.NurseInCharge)
                {
                    throw new DomainException(DomainErrorKind.Forbidden, "Discharge from the board needs the nurse in charge or above.");
                }

                var now = clock.GetUtcNow();
                var events = _engine.Discharge(patientId, by, now);
                await SaveAsync(events, [], now, patientId, ct);
                return events;
            },
            ct);

    /// <summary>Runs the escalation and overdue clocks once. Called by the sweeper, and directly by tests.</summary>
    public Task<IReadOnlyList<WardEvent>> TickAsync(CancellationToken ct = default) =>
        Locked(
            async () =>
            {
                var events = _engine.Tick(clock.GetUtcNow());
                if (events.Count > 0)
                {
                    await SaveAsync(events, [], ct: ct);
                    foreach (var e in events.OfType<AlertChanged>())
                    {
                        LogAlert(logger, e.Alert.Id, e.PatientId, e.Change, e.Alert.Tier, e.Detail);
                    }
                }

                return events;
            },
            ct);

    public Task<IReadOnlyList<BoardRow>> BoardAsync(string ward, CancellationToken ct = default) =>
        Locked(() => Task.FromResult(_engine.Board(ward, clock.GetUtcNow())), ct);

    public Task<IReadOnlyList<string>> WardsAsync(CancellationToken ct = default) =>
        Locked(() => Task.FromResult((IReadOnlyList<string>)_engine.Patients.Select(p => p.Ward).Distinct().Order(StringComparer.Ordinal).ToList()), ct);

    public static News2Score Score(Vitals vitals, Spo2Scale scale)
    {
        var errors = VitalsValidator.Validate(vitals);
        return errors.Count > 0 ? throw new ValidationException("Implausible vital signs.", errors) : News2.Score(vitals, scale);
    }

    public void Dispose() => _gate.Dispose();

    private async Task SaveAsync(IReadOnlyList<WardEvent> events, IEnumerable<PatientState> touched, DateTimeOffset? dischargedAt = null, string? dischargedId = null, CancellationToken ct = default)
    {
        try
        {
            await store.SaveAsync(events, touched, dischargedAt, dischargedId, ct);
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            LogReload(logger, ex);
            await ReloadAsync(CancellationToken.None);
            throw;
        }

        hub.Publish(events);
    }

    private async Task ReloadAsync(CancellationToken ct)
    {
        var engine = NewEngine(options.Value);
        await store.LoadIntoAsync(engine, clock.GetUtcNow(), ct);
        _engine = engine;
    }

    private async Task<T> Locked<T>(Func<Task<T>> action, CancellationToken ct)
    {
        await _gate.WaitAsync(ct);
        try
        {
            return await action();
        }
        finally
        {
            _gate.Release();
        }
    }

    private static WardEngine NewEngine(WardWatchOptions o) => new(SettingsFrom(o));

    [LoggerMessage(Level = LogLevel.Information, Message = "Alert {AlertId} for {PatientId}: {Change} (tier {Tier}) {Detail}")]
    private static partial void LogAlert(ILogger logger, long alertId, string patientId, AlertChange change, Responder tier, string detail);

    [LoggerMessage(Level = LogLevel.Error, Message = "Saving ward events failed; rebuilding the engine from the database")]
    private static partial void LogReload(ILogger logger, Exception exception);
}
