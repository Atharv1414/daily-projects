using System.Diagnostics;
using System.Globalization;
using OrderSaga.Application;
using OrderSaga.Application.Engine;
using OrderSaga.Application.Participants;
using OrderSaga.Application.Persistence;
using OrderSaga.Application.Services;
using OrderSaga.Domain;

namespace OrderSaga.Sim;

public sealed record ChaosSettings(
    int Orders = 2_000,
    int Workers = 4,
    int Seed = 42,
    double UnavailableRate = 0.08,
    double LostReplyRate = 0.04,
    double CrashRate = 0.01,
    double CancelRate = 0.04,
    string? DatabasePath = null);

public sealed record ChaosResult(
    ChaosSettings Settings,
    TimeSpan Wall,
    TimeSpan SimulatedTime,
    int Rounds,
    IReadOnlyList<StatusCount> Statuses,
    MetricsSnapshot Metrics,
    long FaultsUnavailable,
    long FaultsLostReplies,
    int CancelAccepted,
    int CancelRefused,
    InvariantReport Invariants,
    IReadOnlyDictionary<string, int> FailureReasons);

/// <summary>
/// Places a day's worth of seeded checkouts, then lets several engines race through them while the participants
/// throw 503s, lose replies after committing, and engines "crash" between a step and its save. Ends with an audit.
/// </summary>
public static class ChaosRunner
{
    private static readonly string[] Postcodes =
    [
        "LS1 4AP", "M1 1AE", "B2 4QA", "G2 1DY", "EH1 1YZ", "CF10 1EP", "BS1 5TR", "NE1 7RU", "SW1A 1AA", "N1 9GU",
        "E14 5AB", "SE1 9SG", "OX1 2JD", "CB2 1TN", "YO1 7HH", "L1 8JQ", "S1 2HE", "NG1 5FS", "PL1 1EA", "EX4 3LS",
        "AB10 1XG", "DD1 4HN", "IV1 1HY", "TR1 2AA", "LL55 4UR", "SA1 3SN", "HU1 1AA", "DE1 2AA", "LE1 6RB", "NR2 1NH",
    ];

    // Unserved by the courier: a small share of real demand, so compensation after two applied steps is exercised.
    private static readonly string[] Unserved = ["BT1 5GS", "HS1 2DE", "KW15 1HR", "ZE1 0LS"];

    public static async Task<ChaosResult> RunAsync(ChaosSettings settings, TextWriter? progress = null, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(settings);
        var path = settings.DatabasePath ?? Path.Combine(Path.GetTempPath(), $"ordersaga-chaos-{Guid.NewGuid():N}.db");
        var clock = new ManualClock(new DateTimeOffset(2026, 12, 18, 9, 0, 0, TimeSpan.Zero));
        var start = clock.GetUtcNow();
        var faults = new FaultInjector(settings.Seed);
        foreach (var service in "inventory,payments,courier,notifications".Split(','))
        {
            faults.Set(service, new FaultProfile(settings.UnavailableRate, settings.LostReplyRate));
        }

        var options = new OrderSagaOptions { ConnectionString = $"Data Source={path};Pooling=True", LeaseSeconds = 30, ClaimBatchSize = 16 };
        using var runtime = await SagaRuntime.CreateAsync(options, faults, clock, ct: ct);
        var rng = new Random(settings.Seed);
        var ids = new List<Guid>();
        for (var i = 0; i < settings.Orders; i++)
        {
            var placed = await runtime.Orders.PlaceAsync($"chk-{settings.Seed}-{i}", Basket(rng, i), ct);
            ids.Add(placed.Order.Id);
        }

        progress?.WriteLine($"placed {ids.Count:N0} orders");
        var cancelTargets = ids.Where((_, i) => Fnv.Unit($"{settings.Seed}|cancel|{i}") < settings.CancelRate).ToHashSet();

        var engines = Enumerable.Range(0, settings.Workers).Select(_ => runtime.NewEngine()).ToList();
        var crashed = new System.Collections.Concurrent.ConcurrentDictionary<string, bool>(StringComparer.Ordinal);
        foreach (var engine in engines)
        {
            // Each (saga, position) crashes at most once, so the recovered retry gets through.
            engine.CrashAfterStep = (record, _) =>
            {
                var at = $"{settings.Seed}|crash|{record.State.Id}|{record.State.StepIndex}|{record.State.Attempt}|{record.State.Status}";
                return Fnv.Unit(at) < settings.CrashRate && crashed.TryAdd(at, true);
            };
        }

        var watch = Stopwatch.StartNew();
        int accepted = 0, refused = 0, rounds = 0, idle = 0;
        while (idle < 200)
        {
            ct.ThrowIfCancellationRequested();
            rounds++;
            var work = await Task.WhenAll(engines.Select((e, w) => Task.Run(() => e.RunOnceAsync($"engine-{w}", ct), ct)));

            // Customers change their minds a few rounds in, while their sagas are at different steps.
            var window = Math.Max(1, settings.Orders / (settings.Workers * 4));
            if (rounds >= 2 && rounds < 2 + window)
            {
                foreach (var id in cancelTargets.Where(id => (int)(Fnv.Hash(id.ToString()) % (ulong)window) == rounds - 2))
                {
                    try
                    {
                        await runtime.Orders.CancelAsync(id, ct);
                        accepted++;
                    }
                    catch (OrderSagaException)
                    {
                        refused++;
                    }
                }
            }

            if (work.Sum() == 0)
            {
                var active = (await runtime.Store.CountsAsync(ct)).Where(c => c.Status is SagaStatus.Running or SagaStatus.Compensating).Sum(c => c.Count);
                if (active == 0)
                {
                    break;
                }

                // Nothing due yet: jump the clock to the next backoff or lease expiry instead of sleeping.
                clock.Advance(TimeSpan.FromSeconds(1));
                idle++;
            }
            else
            {
                idle = 0;
            }
        }

        watch.Stop();
        var reasons = (await runtime.Store.ListAsync(null, null, 200, ct)).Count > 0
            ? await FailureReasonsAsync(runtime.Database, ct)
            : new Dictionary<string, int>();
        var result = new ChaosResult(
            settings,
            watch.Elapsed,
            clock.GetUtcNow() - start,
            rounds,
            await runtime.Store.CountsAsync(ct),
            runtime.Metrics.Snapshot(),
            faults.UnavailableCount,
            faults.LostReplyCount,
            accepted,
            refused,
            await InvariantChecker.CheckAsync(runtime.Database, ct),
            reasons);
        if (settings.DatabasePath is null)
        {
            Microsoft.Data.Sqlite.SqliteConnection.ClearAllPools();
            foreach (var suffix in new[] { string.Empty, "-wal", "-shm" })
            {
                File.Delete(path + suffix);
            }
        }

        return result;
    }

    /// <summary>A seeded basket: mostly one to three lines, with a few deliberately awkward orders mixed in.</summary>
    public static OrderRequest Basket(Random rng, int index)
    {
        ArgumentNullException.ThrowIfNull(rng);
        var products = Catalogue.Products;
        var lines = new List<OrderLineRequest>();
        var lineCount = rng.NextDouble() switch { < 0.55 => 1, < 0.85 => 2, < 0.97 => 3, _ => 5 };
        for (var i = 0; i < lineCount; i++)
        {
            // Skew towards cheap, popular lines (mugs, candles), as real baskets are.
            var p = products[(int)Math.Floor(Math.Pow(rng.NextDouble(), 1.6) * products.Count)];
            lines.Add(new OrderLineRequest(p.Sku, rng.NextDouble() < 0.8 ? 1 : rng.Next(2, 4)));
        }

        var roll = rng.NextDouble();
        if (roll < 0.012)
        {
            lines = [new("LH-CHAIR-WINDSOR", 10), new("LH-RUG-JUTE", 2)]; // £2,578: over the fraud ceiling
        }

        var postcode = rng.NextDouble() < 0.03 ? Unserved[rng.Next(Unserved.Length)] : Postcodes[rng.Next(Postcodes.Length)];
        var token = rng.NextDouble() < 0.04 ? "tok_declined_" + index.ToString(CultureInfo.InvariantCulture) : "tok_" + index.ToString("x8", CultureInfo.InvariantCulture);
        return new OrderRequest($"cust-{rng.Next(1, 1_500):D5}", lines, postcode, token);
    }

    private static async Task<IReadOnlyDictionary<string, int>> FailureReasonsAsync(Database database, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = """
            SELECT CASE
                     WHEN failure_reason LIKE 'Cancelled%' THEN 'cancelled by customer'
                     WHEN failure_reason LIKE '%Card declined%' THEN 'card declined'
                     WHEN failure_reason LIKE '%fraud ceiling%' THEN 'over fraud ceiling'
                     WHEN failure_reason LIKE '%No courier service%' THEN 'postcode not served'
                     WHEN failure_reason LIKE '%available%' THEN 'out of stock'
                     WHEN failure_reason LIKE '%gave up%' THEN 'retries exhausted'
                     WHEN failure_reason LIKE 'Undo%refused%' THEN 'undo refused (refund)'
                     ELSE COALESCE(failure_reason, '?') END AS reason,
                   COUNT(*)
            FROM sagas WHERE status IN ('Compensated', 'Stuck') GROUP BY reason ORDER BY COUNT(*) DESC
            """;
        var result = new Dictionary<string, int>(StringComparer.Ordinal);
        await using var reader = await cmd.ExecuteReaderAsync(ct);
        while (await reader.ReadAsync(ct))
        {
            result[reader.GetString(0)] = reader.GetInt32(1);
        }

        return result;
    }
}
