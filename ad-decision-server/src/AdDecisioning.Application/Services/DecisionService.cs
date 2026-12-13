using System.Collections.Concurrent;
using AdDecisioning.Domain;
using Microsoft.Extensions.Logging;

namespace AdDecisioning.Application.Services;

/// <summary>What a player sends. The server stamps the time; players do not get to choose it.</summary>
public sealed record AdRequestDto(
    string RequestId,
    string HouseholdId,
    string Region,
    Device Device,
    string ContentId,
    string Genre,
    AgeRating Rating,
    bool ChildrensContent,
    BreakPosition Position,
    int MaxPodSeconds,
    int MaxSlots);

/// <summary>
/// Serves breaks. A retried request id within the replay window returns the original break instead
/// of a second one, so a player retrying after a timeout neither double-spends budget nor double-counts
/// frequency.
/// </summary>
public sealed partial class DecisionService(EngineState state, WriteChannel queue, TimeProvider clock, ILogger<DecisionService> logger)
{
    private static readonly TimeSpan EnqueueTimeout = TimeSpan.FromMilliseconds(250);
    private readonly ConcurrentDictionary<string, (Decision Decision, DateTimeOffset At)> _recent = new(StringComparer.Ordinal);

    public async Task<Decision> DecideAsync(AdRequestDto dto, CancellationToken ct = default)
    {
        Validate(dto);
        if (_recent.TryGetValue(dto.RequestId, out var replay))
        {
            return replay.Decision;
        }

        var now = clock.GetUtcNow();
        var request = new AdRequest(dto.RequestId, dto.HouseholdId, dto.Region, dto.Device, dto.ContentId, dto.Genre, dto.Rating, dto.ChildrensContent, dto.Position, dto.MaxPodSeconds, dto.MaxSlots, now);
        var decisionId = "dec_" + Guid.CreateVersion7(now).ToString("N");

        // Concurrent retries of one request id: only the first to register its id serves a break.
        var placeholder = new Decision(decisionId, dto.RequestId, [], 0, 0, []);
        if (!_recent.TryAdd(dto.RequestId, (placeholder, now)))
        {
            return _recent[dto.RequestId].Decision;
        }

        var decision = state.Engine.Decide(request, state.Book, decisionId);
        _recent[dto.RequestId] = (decision, now);
        if (!await queue.WriteAsync(new DecisionWrite(decision, dto.HouseholdId, now), EnqueueTimeout, ct))
        {
            foreach (var ad in decision.Ads)
            {
                state.Ledger.Release(DecisionEngine.ReservationKey(decisionId, ad.Slot));
            }

            _recent.TryRemove(dto.RequestId, out _);
            LogOverloaded(logger, dto.RequestId);
            throw new OverloadedException("The decision log is behind; retry shortly.");
        }

        return decision;
    }

    public int ForgetBefore(DateTimeOffset cutoff)
    {
        var forgotten = 0;
        foreach (var (key, value) in _recent)
        {
            if (value.At < cutoff && _recent.TryRemove(key, out _))
            {
                forgotten++;
            }
        }

        return forgotten;
    }

    public static void Validate(AdRequestDto dto)
    {
        ArgumentNullException.ThrowIfNull(dto);
        var errors = new List<string>();
        Required(dto.RequestId, "requestId", 80, errors);
        Required(dto.HouseholdId, "householdId", 64, errors);
        Required(dto.Region, "region", 40, errors);
        Required(dto.ContentId, "contentId", 80, errors);
        Required(dto.Genre, "genre", 40, errors);
        if (dto.MaxPodSeconds is < 5 or > 300)
        {
            errors.Add("maxPodSeconds must be 5-300.");
        }

        if (dto.MaxSlots is < 1 or > 8)
        {
            errors.Add("maxSlots must be 1-8.");
        }

        if (!Enum.IsDefined(dto.Device) || !Enum.IsDefined(dto.Rating) || !Enum.IsDefined(dto.Position))
        {
            errors.Add("device, rating or position is not recognised.");
        }

        if (errors.Count > 0)
        {
            throw new ValidationException("The ad request is not valid.", errors);
        }
    }

    private static void Required(string? value, string name, int max, List<string> errors)
    {
        if (string.IsNullOrWhiteSpace(value) || value.Length > max)
        {
            errors.Add($"{name} is required (max {max} characters).");
        }
    }

    [LoggerMessage(Level = LogLevel.Warning, Message = "Write queue full; refused request {RequestId}")]
    private static partial void LogOverloaded(ILogger logger, string requestId);
}

/// <summary>Accepts impression beacons onto the write queue without waiting for the database.</summary>
public sealed class BeaconService(WriteChannel queue, Microsoft.Extensions.Options.IOptions<AdServerOptions> options)
{
    public int Accept(IReadOnlyList<(string DecisionId, int Slot)> beacons)
    {
        ArgumentNullException.ThrowIfNull(beacons);
        var max = options.Value.MaxBeaconsPerCall;
        if (beacons.Count == 0 || beacons.Count > max)
        {
            throw new ValidationException("The beacon batch is not valid.", [$"send between 1 and {max} beacons per call."]);
        }

        if (beacons.Any(b => string.IsNullOrWhiteSpace(b.DecisionId) || b.DecisionId.Length > 80 || b.Slot is < 1 or > 8))
        {
            throw new ValidationException("The beacon batch is not valid.", ["each beacon needs a decisionId and a slot of 1-8."]);
        }

        var unique = beacons.Distinct().ToList();
        if (!queue.TryWrite(new BeaconBatch(unique)))
        {
            throw new OverloadedException("The beacon queue is full; retry shortly.");
        }

        return unique.Count;
    }
}
