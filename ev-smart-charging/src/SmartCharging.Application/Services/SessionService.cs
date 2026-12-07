using Microsoft.Extensions.Logging;
using SmartCharging.Application.Persistence;
using SmartCharging.Domain;

namespace SmartCharging.Application.Services;

public sealed record StartSessionRequest(
    string? SessionId,
    string ChargerId,
    string VehicleRef,
    Priority Priority,
    DateTimeOffset? PluggedInAt,
    DateTimeOffset DepartsAt,
    double RequestedKwh,
    double? FloorKwh,
    double VehicleMaxKw);

public sealed record MeterReading(string MessageId, DateTimeOffset ReadAt, double EnergyKwh);

/// <summary>Plug-in, meter values and unplug: the messages a charge-point backend receives from chargers.</summary>
public sealed partial class SessionService(ChargingStore store, ReplanRequests replans, TimeProvider clock, ILogger<SessionService> logger)
{
    public const double MaxRequestKwh = 200;

    public async Task<SessionRecord> StartAsync(StartSessionRequest request, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(request);
        var now = clock.GetUtcNow();
        var pluggedIn = request.PluggedInAt ?? now;
        var errors = new List<string>();
        if (string.IsNullOrWhiteSpace(request.VehicleRef) || request.VehicleRef.Length > 32)
        {
            errors.Add("vehicleRef must be 1-32 characters.");
        }

        if (request.DepartsAt <= pluggedIn)
        {
            errors.Add("departsAt must be after the plug-in time.");
        }

        if (request.DepartsAt > pluggedIn.AddDays(7))
        {
            errors.Add("departsAt must be within 7 days.");
        }

        if (request.RequestedKwh is <= 0 or > MaxRequestKwh || double.IsNaN(request.RequestedKwh))
        {
            errors.Add($"requestedKwh must be between 0 and {MaxRequestKwh}.");
        }

        if (request.FloorKwh is { } f && (f < 0 || f > request.RequestedKwh))
        {
            errors.Add("floorKwh must be between 0 and requestedKwh.");
        }

        if (request.VehicleMaxKw is <= 0 or > 400)
        {
            errors.Add("vehicleMaxKw must be between 0 and 400.");
        }

        if (!Enum.IsDefined(request.Priority))
        {
            errors.Add("priority is not recognised.");
        }

        if (errors.Count > 0)
        {
            throw new ValidationException("The plug-in request is not valid.", errors);
        }

        var (charger, siteId) = await store.GetChargerAsync(request.ChargerId, ct);
        var floor = request.FloorKwh ?? (request.Priority == Priority.Fleet ? request.RequestedKwh : request.RequestedKwh * 0.5);
        var record = new SessionRecord(
            request.SessionId ?? $"ses-{Guid.NewGuid():N}"[..16],
            charger.Id,
            siteId,
            charger.FeederId,
            request.VehicleRef.Trim(),
            request.Priority,
            pluggedIn,
            request.DepartsAt,
            (long)Math.Round(request.RequestedKwh * 1000),
            (long)Math.Round(floor * 1000),
            Math.Min(request.VehicleMaxKw, charger.RatedKw),
            0,
            "active",
            null);
        await store.InsertSessionAsync(record, ct);
        LogStarted(logger, record.Id, record.ChargerId, record.RequestedWh / 1000.0);
        replans.Request(siteId);
        return record;
    }

    public async Task<MeterOutcome> RecordMeterAsync(string sessionId, MeterReading reading, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(reading);
        if (string.IsNullOrWhiteSpace(reading.MessageId) || reading.MessageId.Length > 64)
        {
            throw new ValidationException("messageId is required (max 64 characters).", ["messageId"]);
        }

        if (reading.EnergyKwh < 0 || double.IsNaN(reading.EnergyKwh) || reading.EnergyKwh > MaxRequestKwh * 2)
        {
            throw new ValidationException("energyKwh is out of range.", ["energyKwh"]);
        }

        var now = clock.GetUtcNow();
        if (reading.ReadAt > now.AddMinutes(5))
        {
            throw new ValidationException("readAt is in the future.", ["readAt"]);
        }

        var outcome = await store.RecordMeterAsync(reading.MessageId, sessionId, reading.ReadAt, (long)Math.Round(reading.EnergyKwh * 1000), now, ct);
        if (!outcome.Duplicate)
        {
            var session = await store.GetSessionAsync(sessionId, ct);
            replans.Request(session.SiteId);
        }

        return outcome;
    }

    public async Task<SessionRecord> StopAsync(string sessionId, CancellationToken ct = default)
    {
        var stopped = await store.StopSessionAsync(sessionId, clock.GetUtcNow(), ct);
        replans.Request(stopped.SiteId);
        return stopped;
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Session {SessionId} started on {ChargerId} asking for {Kwh} kWh")]
    private static partial void LogStarted(ILogger logger, string sessionId, string chargerId, double kwh);
}
