using Screening.Application.Persistence;
using Screening.Domain;

namespace Screening.Application.Pipeline;

/// <summary>A payment instruction as the online banking channel sends it.</summary>
public sealed record PaymentRequest(
    long CustomerId,
    string IdempotencyKey,
    AccountRef Payee,
    string PayeeName,
    AccountKind PayeeKind,
    Money Amount,
    string Reference,
    PaymentChannel Channel,
    bool NewDevice);

public sealed record PaymentOutcome(
    Guid PaymentId,
    PaymentStatus Status,
    int Score,
    IReadOnlyList<Signal> Signals,
    CopOutcome Cop,
    string? CopNameToShow,
    long? CaseId,
    bool Replayed);

/// <summary>Everything the single writer does arrives as one of these, so state changes stay strictly ordered.</summary>
public abstract record WorkItem;

public sealed record ScreenWork(PaymentRequest Request, DateTimeOffset At, TaskCompletionSource<PaymentOutcome> Done) : WorkItem;

/// <summary>A case was released: the payee is now trusted for that customer.</summary>
public sealed record TrustPayeeWork(long CustomerId, string PayeeKey) : WorkItem;

/// <summary>A case confirmed fraud: the receiving account goes on the mule list.</summary>
public sealed record MarkMuleWork(string PayeeKey) : WorkItem;

public sealed class ScreeningOptions
{
    public const string Section = "Screening";

    /// <summary>How many requests may wait; when full, callers wait (back-pressure) up to <see cref="EnqueueTimeout"/>.</summary>
    public int QueueCapacity { get; set; } = 1_000;

    /// <summary>Most items committed in one database transaction.</summary>
    public int MaxBatch { get; set; } = 64;

    public TimeSpan EnqueueTimeout { get; set; } = TimeSpan.FromSeconds(2);

    public TimeSpan LookBack { get; set; } = TimeSpan.FromDays(90);

    public int HoldAt { get; set; } = 40;

    public int BlockAt { get; set; } = 75;

    public int VulnerableHoldAt { get; set; } = 30;

    public RiskThresholds Thresholds => new(HoldAt, BlockAt, VulnerableHoldAt);
}
