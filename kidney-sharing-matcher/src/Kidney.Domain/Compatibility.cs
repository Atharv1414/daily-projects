namespace Kidney.Domain;

public static class Compatibility
{
    /// <summary>The paper check made before a run: blood group, then known antibodies.</summary>
    public static bool IsCompatible(Donor donor, Recipient recipient)
    {
        ArgumentNullException.ThrowIfNull(donor);
        ArgumentNullException.ThrowIfNull(recipient);
        return donor.Blood.CanGiveTo(recipient.Blood) && !donor.Tissue.Overlaps(recipient.Antibodies);
    }

    /// <summary>How far apart two tissue types are, from 1 (no mismatches) to 4 (poorest).</summary>
    public static int MismatchLevel(Donor donor, Recipient recipient)
    {
        ArgumentNullException.ThrowIfNull(donor);
        ArgumentNullException.ThrowIfNull(recipient);
        var foreign = donor.Tissue.Without(recipient.Tissue);
        var (a, b, dr) = (foreign.At(Locus.A).Count, foreign.At(Locus.B).Count, foreign.At(Locus.DR).Count);
        return (dr, b, a) switch
        {
            (0, 0, 0) => 1,
            (0, <= 1, _) => 2,
            (0, 2, _) or (1, <= 1, _) => 3,
            _ => 4,
        };
    }
}

/// <summary>
/// The published UK points for one donor-to-recipient match, in thousandths of a point so that every
/// total is an exact integer.
/// </summary>
public static class MatchScore
{
    public const long PerPoint = 1000;

    private const int CloseInAge = 20;
    private const int OldestGap = 100;

    public static long Of(Participant from, Participant to)
    {
        ArgumentNullException.ThrowIfNull(from);
        ArgumentNullException.ThrowIfNull(to);
        if (to.Recipient is not { } recipient)
        {
            return 0; // a kidney for the waiting list is allocated by a different scheme
        }

        var gap = Math.Abs(from.Donor.Age - to.Donor.Age);
        var waiting = 50L * to.PreviousRuns * PerPoint;
        var sensitisation = recipient.Sensitisation * PerPoint / 2;
        var tissue = (4 - Compatibility.MismatchLevel(from.Donor, recipient)) * 5 * PerPoint;
        var age = gap <= CloseInAge ? 3 * PerPoint : 0;
        var discriminator = Math.Max(0, OldestGap - gap); // under 0.1 of a point: it only separates ties
        return waiting + sensitisation + tissue + age + discriminator;
    }
}
