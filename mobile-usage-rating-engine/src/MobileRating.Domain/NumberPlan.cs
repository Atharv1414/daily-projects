namespace MobileRating.Domain;

/// <summary>How a dialled number is treated for charging.</summary>
public enum DestinationKind
{
    Invalid,
    Emergency,
    FreeToCaller,
    UkGeographic,
    UkMobile,
    PersonalNumber,
    NonGeographic,
    PremiumRate,
    InternationalZoneA,
    InternationalZoneB,
}

/// <summary>A classified destination and, for 084/087/09 numbers, the service provider's charge per minute.</summary>
public readonly record struct Destination(DestinationKind Kind, string Normalised, decimal ServiceChargePerMinute);

/// <summary>
/// A compact model of the UK National Telephone Numbering Plan, enough to decide whether a call is inclusive,
/// free, an access-plus-service-charge call (Ofcom's unbundled tariff rules), premium or international.
/// </summary>
public static class NumberPlan
{
    // Service charges are set by the number range holder; these are representative tiers in pounds per minute.
    private static readonly (string Prefix, decimal Charge)[] ServiceCharges =
    [
        ("0843", 0.07m), ("0844", 0.07m), ("0845", 0.02m), ("0870", 0.13m), ("0871", 0.13m), ("0872", 0.13m),
        ("0873", 0.13m), ("0900", 1.50m), ("0901", 2.00m), ("0905", 3.60m), ("0906", 3.60m), ("0907", 2.50m),
        ("0908", 3.60m), ("0909", 3.60m), ("0911", 1.53m), ("0983", 3.60m),
    ];

    // Europe, the US and Canada share the cheaper zone; everything else is zone B.
    private static readonly string[] ZoneACountryCodes =
    [
        "1", "30", "31", "32", "33", "34", "350", "351", "352", "353", "354", "356", "357", "358", "359", "36",
        "39", "40", "41", "420", "421", "43", "45", "46", "47", "48", "49", "370", "371", "372", "385", "386",
    ];

    /// <summary>Classifies a dialled number in national (07…) or international (+44…, 00…) form.</summary>
    public static Destination Classify(string? dialled)
    {
        if (string.IsNullOrWhiteSpace(dialled))
        {
            return new Destination(DestinationKind.Invalid, string.Empty, 0m);
        }

        var digits = new string([.. dialled.Where(c => !char.IsWhiteSpace(c) && c != '-' && c != '(' && c != ')')]);
        if (digits.StartsWith('+'))
        {
            digits = "00" + digits[1..];
        }

        if (digits.StartsWith("0044", StringComparison.Ordinal))
        {
            digits = "0" + digits[4..];
        }

        if (digits.Length == 0 || !digits.All(char.IsAsciiDigit))
        {
            return new Destination(DestinationKind.Invalid, digits, 0m);
        }

        if (digits is "999" or "112")
        {
            return new Destination(DestinationKind.Emergency, digits, 0m);
        }

        if (digits == "111" || (digits.StartsWith("116", StringComparison.Ordinal) && digits.Length == 6))
        {
            return new Destination(DestinationKind.FreeToCaller, digits, 0m);
        }

        if (digits.StartsWith("00", StringComparison.Ordinal))
        {
            var international = digits[2..];
            if (international.Length < 7)
            {
                return new Destination(DestinationKind.Invalid, digits, 0m);
            }

            var zoneA = ZoneACountryCodes.Any(code => international.StartsWith(code, StringComparison.Ordinal));
            return new Destination(zoneA ? DestinationKind.InternationalZoneA : DestinationKind.InternationalZoneB, digits, 0m);
        }

        if (!digits.StartsWith('0') || digits.Length is < 10 or > 11)
        {
            return new Destination(DestinationKind.Invalid, digits, 0m);
        }

        if (digits.StartsWith("080", StringComparison.Ordinal))
        {
            return new Destination(DestinationKind.FreeToCaller, digits, 0m);
        }

        if (digits.StartsWith("070", StringComparison.Ordinal))
        {
            return new Destination(DestinationKind.PersonalNumber, digits, 0m);
        }

        // 076 is radiopaging, except 07624 (Isle of Man mobiles).
        if (digits.StartsWith("07", StringComparison.Ordinal)
            && (!digits.StartsWith("076", StringComparison.Ordinal) || digits.StartsWith("07624", StringComparison.Ordinal)))
        {
            return new Destination(DestinationKind.UkMobile, digits, 0m);
        }

        if (digits[1] is '1' or '2' or '3')
        {
            return new Destination(DestinationKind.UkGeographic, digits, 0m);
        }

        if (digits.StartsWith("084", StringComparison.Ordinal) || digits.StartsWith("087", StringComparison.Ordinal))
        {
            return new Destination(DestinationKind.NonGeographic, digits, ServiceChargeFor(digits, 0.07m));
        }

        if (digits.StartsWith("09", StringComparison.Ordinal))
        {
            return new Destination(DestinationKind.PremiumRate, digits, ServiceChargeFor(digits, 3.60m));
        }

        return new Destination(DestinationKind.Invalid, digits, 0m);
    }

    private static decimal ServiceChargeFor(string digits, decimal fallback)
    {
        foreach (var (prefix, charge) in ServiceCharges)
        {
            if (digits.StartsWith(prefix, StringComparison.Ordinal))
            {
                return charge;
            }
        }

        return fallback;
    }
}
