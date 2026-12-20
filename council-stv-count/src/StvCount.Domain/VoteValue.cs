using System.Globalization;

namespace StvCount.Domain;

/// <summary>
/// A number of votes held as whole hundred-thousandths. Rule 49(3) calculates transfer values to
/// five decimal places "any remainder being ignored", so integer arithmetic is the rule itself
/// and not an approximation of it. Floating point never touches a total.
/// </summary>
public readonly record struct VoteValue(long Units) : IComparable<VoteValue>
{
    public const long UnitsPerVote = 100_000;

    public static VoteValue Zero => default;

    public static VoteValue One => new(UnitsPerVote);

    public static VoteValue FromVotes(long votes) => new(checked(votes * UnitsPerVote));

    public static VoteValue operator +(VoteValue left, VoteValue right) => new(checked(left.Units + right.Units));

    public static VoteValue operator -(VoteValue left, VoteValue right) => new(checked(left.Units - right.Units));

    public static VoteValue operator *(VoteValue value, int papers) => new(checked(value.Units * papers));

    public static bool operator <(VoteValue left, VoteValue right) => left.Units < right.Units;

    public static bool operator >(VoteValue left, VoteValue right) => left.Units > right.Units;

    public static bool operator <=(VoteValue left, VoteValue right) => left.Units <= right.Units;

    public static bool operator >=(VoteValue left, VoteValue right) => left.Units >= right.Units;

    /// <summary>
    /// Rule 49(3): A / B, where A is the surplus multiplied by the value of the paper when the
    /// candidate received it and B is the candidate's total. The multiplication is done first, in
    /// 128 bits, so the only loss is the one truncation that the rule orders.
    /// </summary>
    public static VoteValue TransferValue(VoteValue surplus, VoteValue valueWhenReceived, VoteValue total)
    {
        ArgumentOutOfRangeException.ThrowIfNegativeOrZero(total.Units);
        ArgumentOutOfRangeException.ThrowIfNegative(surplus.Units);
        return new((long)((Int128)surplus.Units * valueWhenReceived.Units / total.Units));
    }

    public int CompareTo(VoteValue other) => Units.CompareTo(other.Units);

    public override string ToString() =>
        (Units / (decimal)UnitsPerVote).ToString("0.00000", CultureInfo.InvariantCulture);
}
