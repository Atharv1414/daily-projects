using System.Collections.Immutable;
using AdDecisioning.Application.Persistence;
using AdDecisioning.Domain;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace AdDecisioning.Application.Services;

/// <summary>
/// The in-memory serving state: the campaign book snapshot, budget ledger, household history and the
/// engine. The book is an immutable array swapped atomically on change, so a decision always sees
/// one consistent version and never takes a lock to read it.
/// </summary>
public sealed partial class EngineState
{
    private readonly AdStore _store;
    private readonly ILogger<EngineState> _logger;
    private ImmutableArray<LineItem> _book = [];
    private ImmutableDictionary<string, int> _versions = ImmutableDictionary<string, int>.Empty;

    public EngineState(AdStore store, IOptions<AdServerOptions> options, ILogger<EngineState> logger)
    {
        ArgumentNullException.ThrowIfNull(options);
        _store = store;
        _logger = logger;
        var o = options.Value;
        Ledger = new BudgetLedger();
        Frequency = new FrequencyStore(TimeSpan.FromHours(24));
        Pacing = new PacingController(TrafficCurve.UkStreaming);
        Engine = new DecisionEngine(Ledger, Frequency, Pacing, new KnapsackPodAssembler(), new EngineSettings(o.MaxAdSecondsPerHour, o.ReservationTtlSeconds, IncludeTrace: true, UseShadowPrices: o.UseShadowPrices));
    }

    public BudgetLedger Ledger { get; }

    public FrequencyStore Frequency { get; }

    public PacingController Pacing { get; }

    public DecisionEngine Engine { get; }

    public ImmutableArray<LineItem> Book => _book;

    public int VersionOf(string lineItemId) => _versions.TryGetValue(lineItemId, out var v) ? v : 0;

    public async Task ReloadAsync(CancellationToken ct = default)
    {
        var rows = await _store.LineItemsAsync(ct);
        foreach (var (line, _) in rows)
        {
            Ledger.SetCap(line.Id, line.Tier == Tier.House ? 0 : line.ImpressionGoal);
        }

        _versions = rows.ToImmutableDictionary(r => r.Line.Id, r => r.Version, StringComparer.Ordinal);
        ImmutableInterlocked.InterlockedExchange(ref _book, [.. rows.Select(r => r.Line)]);
        LogReloaded(_logger, rows.Count);
    }

    /// <summary>After a restart: delivered counts from impressions, and 24 hours of household history from decisions.</summary>
    public async Task RehydrateAsync(DateTimeOffset now, CancellationToken ct = default)
    {
        await ReloadAsync(ct);
        foreach (var row in await _store.DeliveryAsync(ct))
        {
            Ledger.SetDelivered(row.LineItemId, row.Impressions);
        }

        var recent = await _store.RecentSlotsAsync(now.AddHours(-24), ct);
        foreach (var group in recent.GroupBy(r => (r.HouseholdId, r.At)))
        {
            Frequency.Record(group.Key.HouseholdId, group.Key.At, group.Select(g => g.Ad));
        }

        LogRehydrated(_logger, recent.Count);
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Loaded {Count} line items")]
    private static partial void LogReloaded(ILogger logger, int count);

    [LoggerMessage(Level = LogLevel.Information, Message = "Rebuilt household history from {Count} recent slots")]
    private static partial void LogRehydrated(ILogger logger, int count);
}
