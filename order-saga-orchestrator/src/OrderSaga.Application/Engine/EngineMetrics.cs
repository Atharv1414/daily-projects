using System.Collections.Concurrent;
using System.Diagnostics.Metrics;
using OrderSaga.Domain;

namespace OrderSaga.Application.Engine;

public sealed record StepStats(string Action, long Calls, long Succeeded, long Transient, long Permanent, long Unknown, double P50Ms, double P95Ms);

public sealed record MetricsSnapshot(
    IReadOnlyList<StepStats> Steps,
    long LeasesLost,
    long SimulatedCrashes,
    long Cancellations,
    IReadOnlyDictionary<string, long> Finished);

/// <summary>
/// In-process counters plus a <see cref="Meter"/> so the same numbers can be scraped by OpenTelemetry. Latencies keep
/// a bounded reservoir per action (the most recent 4,096) for percentiles.
/// </summary>
public sealed class EngineMetrics : IDisposable
{
    public const string MeterName = "OrderSaga.Engine";
    private const int Reservoir = 4096;

    private readonly Meter _meter = new(MeterName);
    private readonly Counter<long> _steps;
    private readonly Histogram<double> _latency;
    private readonly ConcurrentDictionary<string, ActionCounters> _actions = new(StringComparer.Ordinal);
    private readonly ConcurrentDictionary<string, long> _finished = new(StringComparer.Ordinal);
    private long _leasesLost;
    private long _crashes;
    private long _cancellations;

    public EngineMetrics()
    {
        _steps = _meter.CreateCounter<long>("saga.steps", description: "Step tries by action and outcome");
        _latency = _meter.CreateHistogram<double>("saga.step.duration", unit: "ms");
    }

    public void Step(StepName step, bool compensation, OutcomeKind outcome, double ms)
    {
        var action = compensation ? $"Undo{step}" : step.ToString();
        _steps.Add(1, new KeyValuePair<string, object?>("action", action), new KeyValuePair<string, object?>("outcome", outcome.ToString()));
        _latency.Record(ms, new KeyValuePair<string, object?>("action", action));
        _actions.GetOrAdd(action, _ => new ActionCounters()).Record(outcome, ms);
    }

    public void LeaseLost() => Interlocked.Increment(ref _leasesLost);

    public void SimulatedCrash() => Interlocked.Increment(ref _crashes);

    public void Cancellation() => Interlocked.Increment(ref _cancellations);

    public void Finished(SagaStatus status) => _finished.AddOrUpdate(status.ToString(), 1, (_, n) => n + 1);

    public MetricsSnapshot Snapshot()
    {
        var steps = _actions.OrderBy(a => a.Key, StringComparer.Ordinal).Select(a => a.Value.Stats(a.Key)).ToList();
        return new MetricsSnapshot(steps, Interlocked.Read(ref _leasesLost), Interlocked.Read(ref _crashes), Interlocked.Read(ref _cancellations), new Dictionary<string, long>(_finished, StringComparer.Ordinal));
    }

    public void Dispose() => _meter.Dispose();

    private sealed class ActionCounters
    {
        private readonly long[] _byOutcome = new long[4];
        private readonly double[] _samples = new double[Reservoir];
        private long _count;

        public void Record(OutcomeKind outcome, double ms)
        {
            Interlocked.Increment(ref _byOutcome[(int)outcome]);
            var n = Interlocked.Increment(ref _count);
            _samples[(n - 1) % Reservoir] = ms;
        }

        public StepStats Stats(string action)
        {
            var count = Interlocked.Read(ref _count);
            var sample = _samples.Take((int)Math.Min(count, Reservoir)).Order().ToArray();
            double Pct(double p) => sample.Length == 0 ? 0 : sample[(int)Math.Min(sample.Length - 1, Math.Floor(p * sample.Length))];
            return new StepStats(action, count, _byOutcome[0], _byOutcome[1], _byOutcome[2], _byOutcome[3], Math.Round(Pct(0.50), 3), Math.Round(Pct(0.95), 3));
        }
    }
}
