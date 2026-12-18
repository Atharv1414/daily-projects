namespace OrderSaga.Domain;

/// <summary>
/// Garcia-Molina and Salem's three kinds of saga step. Compensatable steps can be undone; the single pivot
/// is the point of no return; retriable steps after the pivot must eventually succeed, so they are only retried.
/// </summary>
public enum StepKind
{
    Compensatable,
    Pivot,
    Retriable,
}

public enum StepName
{
    ReserveStock,
    AuthorisePayment,
    BookCourier,
    CapturePayment,
    CommitStock,
    SendConfirmation,
}

/// <summary>One step: how often to try it, how long one try may take, and whether it can be undone.</summary>
public sealed record StepDefinition(StepName Name, StepKind Kind, int MaxAttempts, TimeSpan Timeout);

/// <summary>The order-fulfilment saga. The order of the list is the order of execution.</summary>
public sealed class SagaDefinition
{
    public SagaDefinition(IReadOnlyList<StepDefinition> steps, int maxCompensationAttempts, BackoffPolicy backoff)
    {
        ArgumentNullException.ThrowIfNull(steps);
        if (steps.Count == 0)
        {
            throw new ArgumentException("A saga needs at least one step.", nameof(steps));
        }

        var pivots = steps.Select((s, i) => (s, i)).Where(x => x.s.Kind == StepKind.Pivot).ToList();
        if (pivots.Count != 1)
        {
            throw new ArgumentException("A saga has exactly one pivot step.", nameof(steps));
        }

        PivotIndex = pivots[0].i;
        if (steps.Take(PivotIndex).Any(s => s.Kind != StepKind.Compensatable) || steps.Skip(PivotIndex + 1).Any(s => s.Kind != StepKind.Retriable))
        {
            throw new ArgumentException("Steps before the pivot must be compensatable and steps after it retriable.", nameof(steps));
        }

        if (steps.Any(s => s.MaxAttempts < 1) || maxCompensationAttempts < 1)
        {
            throw new ArgumentException("Attempt limits must be at least 1.", nameof(steps));
        }

        Steps = steps;
        MaxCompensationAttempts = maxCompensationAttempts;
        Backoff = backoff ?? throw new ArgumentNullException(nameof(backoff));
    }

    public IReadOnlyList<StepDefinition> Steps { get; }

    public int PivotIndex { get; }

    public int MaxCompensationAttempts { get; }

    public BackoffPolicy Backoff { get; }

    public StepDefinition this[int index] => Steps[index];

    public static SagaDefinition Fulfilment(BackoffPolicy? backoff = null) => new(
        [
            new(StepName.ReserveStock, StepKind.Compensatable, 5, TimeSpan.FromSeconds(2)),
            new(StepName.AuthorisePayment, StepKind.Compensatable, 5, TimeSpan.FromSeconds(5)),
            new(StepName.BookCourier, StepKind.Compensatable, 5, TimeSpan.FromSeconds(3)),
            new(StepName.CapturePayment, StepKind.Pivot, 6, TimeSpan.FromSeconds(5)),
            new(StepName.CommitStock, StepKind.Retriable, 12, TimeSpan.FromSeconds(2)),
            new(StepName.SendConfirmation, StepKind.Retriable, 12, TimeSpan.FromSeconds(2)),
        ],
        maxCompensationAttempts: 12,
        backoff ?? BackoffPolicy.Default);
}

/// <summary>Capped exponential backoff with deterministic "full jitter" (seeded by saga and attempt, so tests are repeatable).</summary>
public sealed record BackoffPolicy(TimeSpan Base, TimeSpan Cap)
{
    public static BackoffPolicy Default { get; } = new(TimeSpan.FromMilliseconds(200), TimeSpan.FromSeconds(30));

    /// <summary>Delay before attempt <paramref name="attempt"/> (1-based count of failures so far).</summary>
    public TimeSpan Delay(Guid sagaId, int attempt)
    {
        var exponent = Math.Min(attempt - 1, 20);
        var ceiling = Math.Min(Cap.TotalMilliseconds, Base.TotalMilliseconds * Math.Pow(2, exponent));
        var unit = Fnv.Unit(sagaId.ToString("N") + ":" + attempt.ToString(System.Globalization.CultureInfo.InvariantCulture));

        // Half fixed, half jittered: never zero, never above the ceiling.
        return TimeSpan.FromMilliseconds((ceiling / 2) + (ceiling / 2 * unit));
    }
}

/// <summary>FNV-1a: stable across processes, unlike <see cref="HashCode"/>.</summary>
public static class Fnv
{
    public static ulong Hash(string text)
    {
        ArgumentNullException.ThrowIfNull(text);
        var hash = 14695981039346656037UL;
        foreach (var c in text)
        {
            hash ^= c;
            hash *= 1099511628211UL;
        }

        return hash;
    }

    /// <summary>A value in [0, 1). FNV's high bits mix poorly for short suffixes, so finish with MurmurHash3's fmix64.</summary>
    public static double Unit(string text)
    {
        var h = Hash(text);
        h ^= h >> 33;
        h *= 0xff51afd7ed558ccdUL;
        h ^= h >> 33;
        h *= 0xc4ceb9fe1a85ec53UL;
        h ^= h >> 33;
        return (h >> 11) / (double)(1UL << 53);
    }
}
