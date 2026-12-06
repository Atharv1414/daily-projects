using System.Text.RegularExpressions;

namespace MobileRating.Domain;

/// <summary>The kind of network usage a call detail record (CDR) describes.</summary>
public enum UsageType
{
    Voice,
    Sms,
    Data,
}

/// <summary>
/// One mobile-originated usage record as delivered by the mediation platform.
/// <para><see cref="Quantity"/> is seconds for voice, message count for SMS and bytes for data.</para>
/// </summary>
/// <param name="EventId">Unique id within <paramref name="Source"/>; (Source, EventId) is the idempotency key.</param>
/// <param name="Country">ISO 3166-1 alpha-2 code of the network the subscriber was attached to.</param>
public sealed record UsageEvent(
    string Source,
    string EventId,
    string Msisdn,
    UsageType Type,
    DateTimeOffset StartedAt,
    long Quantity,
    string? CalledNumber,
    string Country);

/// <summary>Structural validation of a usage record before it is accepted for rating.</summary>
public static partial class UsageValidator
{
    /// <summary>Longest voice call the network can produce before the switch forces a release (4 hours).</summary>
    public const long MaxCallSeconds = 4 * 60 * 60;

    /// <summary>Largest single data session record (50 GiB) before it is treated as corrupt.</summary>
    public const long MaxDataBytes = 50L * 1024 * 1024 * 1024;

    [GeneratedRegex("^447[0-9]{9}$")]
    private static partial Regex UkMobileMsisdn();

    [GeneratedRegex("^[A-Z]{2}$")]
    private static partial Regex CountryCode();

    /// <summary>True for a UK mobile number in international format without the plus (447xxxxxxxxx).</summary>
    public static bool IsUkMobile(string? msisdn) => UkMobileMsisdn().IsMatch(msisdn ?? string.Empty);

    /// <summary>Returns every problem with the record; an empty list means it can be rated.</summary>
    public static IReadOnlyList<string> Validate(UsageEvent e, DateTimeOffset now)
    {
        ArgumentNullException.ThrowIfNull(e);
        var errors = new List<string>();
        if (string.IsNullOrWhiteSpace(e.Source) || e.Source.Length > 40)
        {
            errors.Add("source must be 1-40 characters");
        }

        if (string.IsNullOrWhiteSpace(e.EventId) || e.EventId.Length > 64)
        {
            errors.Add("eventId must be 1-64 characters");
        }

        if (!IsUkMobile(e.Msisdn))
        {
            errors.Add("msisdn must be a UK mobile number in international format (447xxxxxxxxx)");
        }

        if (!CountryCode().IsMatch(e.Country ?? string.Empty))
        {
            errors.Add("country must be an ISO 3166-1 alpha-2 code");
        }

        if (e.StartedAt > now.AddMinutes(5))
        {
            errors.Add("startedAt is in the future");
        }

        switch (e.Type)
        {
            case UsageType.Voice when e.Quantity is < 0 or > MaxCallSeconds:
                errors.Add($"voice duration must be 0-{MaxCallSeconds} seconds");
                break;
            case UsageType.Sms when e.Quantity is < 1 or > 10:
                errors.Add("sms quantity must be 1-10 segments");
                break;
            case UsageType.Data when e.Quantity is < 0 or > MaxDataBytes:
                errors.Add("data volume must be 0-50 GiB");
                break;
            default:
                break;
        }

        if (e.Type != UsageType.Data && string.IsNullOrWhiteSpace(e.CalledNumber))
        {
            errors.Add("calledNumber is required for voice and SMS");
        }

        return errors;
    }
}
