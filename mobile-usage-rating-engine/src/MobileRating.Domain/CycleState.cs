namespace MobileRating.Domain;

/// <summary>
/// Running usage counters for one subscriber in one billing cycle. Rating is order-dependent (whoever uses the
/// last inclusive minute decides which call is charged), so this state is the single thing the rater reads and
/// writes. It is serialised as JSON next to the cycle in the database.
/// </summary>
public sealed class CycleState
{
    public long VoiceSecondsUsed { get; set; }

    public int TextsUsed { get; set; }

    public long DataBytesUsed { get; set; }

    public long EuDataBytesUsed { get; set; }

    /// <summary>Out-of-bundle charges so far, counted against the customer's spend cap.</summary>
    public decimal ChargesToDate { get; set; }

    public bool CapReached { get; set; }

    public HashSet<DateOnly> EuPassDays { get; set; } = [];

    public DateTimeOffset? LastEventAt { get; set; }

    public string? LastEventId { get; set; }

    public int EventsRated { get; set; }

    public CycleState Clone() => new()
    {
        VoiceSecondsUsed = VoiceSecondsUsed,
        TextsUsed = TextsUsed,
        DataBytesUsed = DataBytesUsed,
        EuDataBytesUsed = EuDataBytesUsed,
        ChargesToDate = ChargesToDate,
        CapReached = CapReached,
        EuPassDays = [.. EuPassDays],
        LastEventAt = LastEventAt,
        LastEventId = LastEventId,
        EventsRated = EventsRated,
    };

    /// <summary>True when the event sorts before the last one rated, so rating it now would be out of order.</summary>
    public bool IsOutOfOrder(UsageEvent e) =>
        LastEventAt is { } last
        && (e.StartedAt < last || (e.StartedAt == last && string.CompareOrdinal(e.EventId, LastEventId) < 0));
}
