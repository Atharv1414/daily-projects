namespace AdDecisioning.Domain;

/// <summary>UK wall-clock helpers. Dayparts and the HFSS watershed are in UK local time, not UTC.</summary>
public static class UkClock
{
    private static readonly TimeZoneInfo London = TimeZoneInfo.FindSystemTimeZoneById("Europe/London");

    public static DateTimeOffset ToUk(DateTimeOffset instant) => TimeZoneInfo.ConvertTime(instant, London);

    /// <summary>Minutes past UK midnight, 0..1439.</summary>
    public static int MinuteOfDay(DateTimeOffset instant)
    {
        var local = ToUk(instant);
        return (local.Hour * 60) + local.Minute;
    }
}

/// <summary>
/// Content and scheduling rules modelled on the UK regime: less healthy (HFSS) food and drink may not be
/// shown between 05:30 and 21:00, and alcohol, gambling and HFSS ads never appear around children's
/// programmes or content rated U or PG. Targeting rules are checked in the same pass so that the
/// trace reports one reason per line item.
/// </summary>
public static class Policy
{
    public const int HfssBanStartMinute = (5 * 60) + 30;
    public const int HfssBanEndMinute = 21 * 60;

    public static bool IsProtectedCategory(AdCategory category) =>
        category is AdCategory.Alcohol or AdCategory.Gambling or AdCategory.HfssFood;

    public static bool IsProtectedAudience(AdRequest request) =>
        request.ChildrensContent || request.Rating is AgeRating.U or AgeRating.PG;

    public static bool InHfssWatershed(DateTimeOffset at)
    {
        var minute = UkClock.MinuteOfDay(at);
        return minute >= HfssBanStartMinute && minute < HfssBanEndMinute;
    }

    /// <summary>The first rule the line item breaks for this request, or null when it may be considered.</summary>
    public static Rejection? Check(LineItem line, AdRequest request)
    {
        ArgumentNullException.ThrowIfNull(line);
        ArgumentNullException.ThrowIfNull(request);
        if (!line.Active)
        {
            return Rejection.Inactive;
        }

        if (request.At < line.FlightStart || request.At >= line.FlightEnd)
        {
            return Rejection.OutsideFlight;
        }

        if (IsProtectedCategory(line.Category) && IsProtectedAudience(request))
        {
            return Rejection.ProtectedAudience;
        }

        if (line.Category == AdCategory.HfssFood && InHfssWatershed(request.At))
        {
            return Rejection.HfssWatershed;
        }

        var t = line.Targeting;
        if (!Matches(t.Regions, request.Region))
        {
            return Rejection.Region;
        }

        if (t.Devices is { Count: > 0 } devices && !devices.Contains(request.Device))
        {
            return Rejection.Device;
        }

        if (!Matches(t.Genres, request.Genre))
        {
            return Rejection.Genre;
        }

        if (t.Positions is { Count: > 0 } positions && !positions.Contains(request.Position))
        {
            return Rejection.Position;
        }

        if (!InDaypart(t, request.At))
        {
            return Rejection.Daypart;
        }

        return null;
    }

    /// <summary>Daypart in whole UK hours; a start after the end wraps midnight (e.g. 22 to 2).</summary>
    public static bool InDaypart(Targeting targeting, DateTimeOffset at)
    {
        ArgumentNullException.ThrowIfNull(targeting);
        if (targeting.StartHour is not { } start || targeting.EndHour is not { } end)
        {
            return true;
        }

        var hour = UkClock.ToUk(at).Hour;
        return start <= end ? hour >= start && hour < end : hour >= start || hour < end;
    }

    private static bool Matches(IReadOnlyList<string>? allowed, string value) =>
        allowed is not { Count: > 0 } || allowed.Contains(value, StringComparer.OrdinalIgnoreCase);
}

/// <summary>
/// Re-checks a finished break with deliberately separate, simpler logic. The simulator and tests run it
/// over every decision, so a bug in the eligibility filter or the optimiser cannot hide behind itself.
/// </summary>
public static class PolicyAuditor
{
    public static IReadOnlyList<string> Audit(AdRequest request, Decision decision, IReadOnlyDictionary<string, LineItem> lines)
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentNullException.ThrowIfNull(decision);
        ArgumentNullException.ThrowIfNull(lines);
        var problems = new List<string>();
        var categories = new HashSet<AdCategory>();
        var advertisers = new HashSet<string>(StringComparer.Ordinal);
        var seconds = 0;
        var minute = UkClock.MinuteOfDay(request.At);
        var kids = request.ChildrensContent || request.Rating <= AgeRating.PG;
        foreach (var ad in decision.Ads)
        {
            var line = lines[ad.LineItemId];
            seconds += ad.DurationSeconds;
            if (!categories.Add(line.Category))
            {
                problems.Add($"{request.RequestId}: two {line.Category} ads in one break");
            }

            if (!advertisers.Add(line.Advertiser))
            {
                problems.Add($"{request.RequestId}: {line.Advertiser} appears twice");
            }

            if (kids && line.Category is AdCategory.Alcohol or AdCategory.Gambling or AdCategory.HfssFood)
            {
                problems.Add($"{request.RequestId}: {line.Category} around children's content");
            }

            if (line.Category == AdCategory.HfssFood && minute >= 330 && minute < 1260)
            {
                problems.Add($"{request.RequestId}: HFSS ad at minute {minute}");
            }

            if (line.Creatives.All(c => c.Id != ad.CreativeId))
            {
                problems.Add($"{request.RequestId}: creative {ad.CreativeId} not on {line.Id}");
            }
        }

        if (seconds > decision.PodSecondsOffered)
        {
            problems.Add($"{request.RequestId}: {seconds}s placed in a {decision.PodSecondsOffered}s break");
        }

        if (decision.Ads.Count > request.MaxSlots)
        {
            problems.Add($"{request.RequestId}: {decision.Ads.Count} slots, max {request.MaxSlots}");
        }

        var firsts = decision.Ads.Select((a, i) => (lines[a.LineItemId].FirstInBreak, i)).Where(x => x.FirstInBreak).ToList();
        if (firsts.Count > 0 && firsts[0].i != 0)
        {
            problems.Add($"{request.RequestId}: first-in-break line not in slot 1");
        }

        return problems;
    }
}
