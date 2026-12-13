namespace AdDecisioning.Domain;

/// <summary>Delivery priority. Lower numbers win a slot before any revenue comparison is made.</summary>
public enum Tier
{
    Sponsorship = 1,
    Guaranteed = 2,
    Standard = 3,
    House = 4,
}

/// <summary>Product category, used for policy rules and competitive separation inside a break.</summary>
public enum AdCategory
{
    Automotive,
    Alcohol,
    Gambling,
    HfssFood,
    Food,
    Finance,
    Telecoms,
    Retail,
    Travel,
    Entertainment,
    Promo,
}

public enum AgeRating
{
    U,
    PG,
    Twelve,
    Fifteen,
    Eighteen,
}

public enum Device
{
    ConnectedTv,
    Mobile,
    Desktop,
    Tablet,
}

public enum BreakPosition
{
    PreRoll,
    MidRoll,
    PostRoll,
}

/// <summary>Who a line item may reach. A null or empty list means "any".</summary>
public sealed record Targeting(
    IReadOnlyList<string>? Regions = null,
    IReadOnlyList<Device>? Devices = null,
    IReadOnlyList<string>? Genres = null,
    IReadOnlyList<BreakPosition>? Positions = null,
    int? StartHour = null,
    int? EndHour = null)
{
    public static readonly Targeting Anyone = new();
}

/// <summary>At most <see cref="MaxImpressions"/> per household in any rolling <see cref="WindowMinutes"/>.</summary>
public sealed record FrequencyCap(int MaxImpressions, int WindowMinutes);

public sealed record Creative(string Id, int DurationSeconds);

/// <summary>
/// A bookable unit of a campaign. <see cref="ImpressionGoal"/> is the contracted goal for sponsorship and
/// guaranteed tiers and a hard budget cap for standard; 0 means uncapped (house promos only).
/// Revenue per impression in millipence equals <see cref="CpmPence"/> (CPM pence / 1000 impressions).
/// </summary>
public sealed record LineItem(
    string Id,
    string Advertiser,
    Tier Tier,
    AdCategory Category,
    long CpmPence,
    long ImpressionGoal,
    DateTimeOffset FlightStart,
    DateTimeOffset FlightEnd,
    IReadOnlyList<Creative> Creatives,
    Targeting Targeting,
    FrequencyCap? Cap = null,
    bool FirstInBreak = false,
    bool Active = true);

/// <summary>One ad break opportunity sent by a player.</summary>
public sealed record AdRequest(
    string RequestId,
    string HouseholdId,
    string Region,
    Device Device,
    string ContentId,
    string Genre,
    AgeRating Rating,
    bool ChildrensContent,
    BreakPosition Position,
    int MaxPodSeconds,
    int MaxSlots,
    DateTimeOffset At);

public sealed record PlacedAd(int Slot, string LineItemId, string Advertiser, string CreativeId, int DurationSeconds, Tier Tier, long PriceMillipence);

/// <summary>Why a line item did not make it into the break.</summary>
public enum Rejection
{
    Inactive,
    OutsideFlight,
    Region,
    Device,
    Genre,
    Position,
    Daypart,
    HfssWatershed,
    ProtectedAudience,
    FrequencyCapped,
    BudgetExhausted,
    PacingThrottled,
    NoCreativeFits,
    LostInOptimiser,
    ReservationRace,
}

public sealed record CandidateTrace(string LineItemId, Tier Tier, Rejection? Rejected, double PacingRatio, long Value);

public sealed record Decision(
    string DecisionId,
    string RequestId,
    IReadOnlyList<PlacedAd> Ads,
    int PodSecondsOffered,
    int PodSecondsFilled,
    IReadOnlyList<CandidateTrace> Trace)
{
    public long RevenueMillipence => Ads.Sum(a => a.PriceMillipence);
}

/// <summary>
/// UK TV-style pricing: rates are quoted per 30-second equivalent and scaled by a length factor,
/// so a 10" spot costs half a 30" and a 60" costs double.
/// </summary>
public static class LengthFactor
{
    private static readonly Dictionary<int, int> Percent = new()
    {
        [5] = 35,
        [10] = 50,
        [15] = 65,
        [20] = 80,
        [30] = 100,
        [40] = 130,
        [45] = 145,
        [60] = 200,
        [90] = 300,
    };

    public static IReadOnlyCollection<int> AllowedDurations => Percent.Keys;

    public static bool IsAllowed(int seconds) => Percent.ContainsKey(seconds);

    public static int PercentFor(int seconds) =>
        Percent.TryGetValue(seconds, out var p) ? p : throw new ArgumentOutOfRangeException(nameof(seconds), seconds, "Unsupported spot length.");

    /// <summary>Price of one impression in millipence for a spot of this length.</summary>
    public static long Price(long cpmPence, int seconds) => cpmPence * PercentFor(seconds) / 100;
}

/// <summary>
/// Optimiser value of placing a creative, in 30-second equivalents. Tier dominates (a sponsorship
/// beats any mix of standard spots that fits in a break); within a tier, the paced price decides.
/// Both terms scale with the length factor, so the optimiser cannot "win" by cramming in more,
/// shorter spots: a 10" spot is worth half a 30" of the same line. House promos carry a token value
/// so spare seconds are filled rather than left as dead air. The candidate's shadow price (the
/// expected value of the future impression this one uses up) is subtracted per impression.
/// </summary>
public static class PodValue
{
    public static long TierWeight(Tier tier) => tier switch
    {
        Tier.Sponsorship => 1_000_000_000_000,
        Tier.Guaranteed => 1_000_000_000,
        Tier.Standard => 0,
        _ => 100,
    };

    public static long Of(Candidate candidate, Creative creative)
    {
        ArgumentNullException.ThrowIfNull(candidate);
        ArgumentNullException.ThrowIfNull(creative);
        return ((TierWeight(candidate.Line.Tier) + candidate.Value) * LengthFactor.PercentFor(creative.DurationSeconds) / 100) - candidate.ShadowPrice;
    }
}
