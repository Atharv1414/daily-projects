using System.Globalization;
using OrderSaga.Domain;

namespace OrderSaga.Application.Participants;

/// <summary>How badly one simulated service behaves. Rates are probabilities per call.</summary>
public sealed record FaultProfile(double UnavailableRate = 0, double LostReplyRate = 0, double SlowRate = 0, TimeSpan SlowLatency = default)
{
    public static FaultProfile None { get; } = new();
}

public readonly record struct FaultDecision(bool Unavailable, bool LoseReply, TimeSpan Latency);

/// <summary>
/// Seeded, per-call fault decisions. The decision depends only on (seed, service, key, attempt), so a run is
/// reproducible no matter how the workers interleave, and a retry gets a fresh roll rather than the same failure.
/// </summary>
public sealed class FaultInjector
{
    private readonly Dictionary<string, FaultProfile> _profiles = new(StringComparer.Ordinal);
    private long _unavailable;
    private long _lostReplies;
    private long _slow;

    public FaultInjector(int seed = 7) => Seed = seed;

    public int Seed { get; }

    public long UnavailableCount => Interlocked.Read(ref _unavailable);

    public long LostReplyCount => Interlocked.Read(ref _lostReplies);

    public long SlowCount => Interlocked.Read(ref _slow);

    /// <summary>When false, every call succeeds untroubled (handy for one test that needs a clean path).</summary>
    public bool Enabled { get; set; } = true;

    public FaultInjector Set(string service, FaultProfile profile)
    {
        lock (_profiles)
        {
            _profiles[service] = profile;
        }

        return this;
    }

    public FaultDecision Decide(string service, string key, int attempt)
    {
        FaultProfile? profile;
        lock (_profiles)
        {
            _profiles.TryGetValue(service, out profile);
        }

        if (!Enabled || profile is null)
        {
            return default;
        }

        var basis = string.Create(CultureInfo.InvariantCulture, $"{Seed}|{service}|{key}|{attempt}");
        var unavailable = Fnv.Unit(basis + "|503") < profile.UnavailableRate;
        var lost = !unavailable && Fnv.Unit(basis + "|lost") < profile.LostReplyRate;
        var slow = Fnv.Unit(basis + "|slow") < profile.SlowRate;
        if (unavailable)
        {
            Interlocked.Increment(ref _unavailable);
        }

        if (lost)
        {
            Interlocked.Increment(ref _lostReplies);
        }

        if (slow)
        {
            Interlocked.Increment(ref _slow);
        }

        return new FaultDecision(unavailable, lost, slow ? profile.SlowLatency : TimeSpan.Zero);
    }
}
