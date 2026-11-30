namespace PolicyStore.Domain;

/// <summary>One line of a premium calculation, kept so an underwriter can explain every penny.</summary>
public sealed record RatingStep(string Description, decimal Factor, Money Running);

/// <summary>Net premium, Insurance Premium Tax and the gross amount the customer pays.</summary>
public sealed record PremiumBreakdown(Money Net, Money Ipt, Money Gross, IReadOnlyList<RatingStep> Steps)
{
    public static PremiumBreakdown FromNet(Money net, IReadOnlyList<RatingStep> steps)
    {
        var ipt = net.Times(RateTable.IptRate);
        return new PremiumBreakdown(net, ipt, net + ipt, steps);
    }
}

public sealed record UnderwritingResult(bool Accepted, IReadOnlyList<string> Reasons, PremiumBreakdown? Premium);

/// <summary>
/// Rates for one version of the home product. Real insurers have hundreds of factors; this keeps the
/// shape (base rate per £1,000, multiplicative relativities, discounts, minimum premium, IPT) with a few.
/// </summary>
public sealed record RateTable(
    string Version,
    decimal BuildingsRatePerThousand,
    decimal ContentsRatePerThousand,
    Money MinimumNetPremium,
    Money MaxBuildingsSumInsured,
    Money MinBuildingsSumInsured,
    Money MaxContentsSumInsured)
{
    /// <summary>Standard rate of UK Insurance Premium Tax.</summary>
    public const decimal IptRate = 0.12m;

    public static RateTable Current { get; } = new(
        "HOME-2026.2",
        BuildingsRatePerThousand: 0.62m,
        ContentsRatePerThousand: 2.95m,
        MinimumNetPremium: Money.FromPounds(120),
        MaxBuildingsSumInsured: Money.FromPounds(1_500_000),
        MinBuildingsSumInsured: Money.FromPounds(50_000),
        MaxContentsSumInsured: Money.FromPounds(250_000));

    private static readonly Dictionary<string, (char Band, decimal Factor)> AreaBands = new(StringComparer.Ordinal)
    {
        ["EC"] = ('E', 1.45m),
        ["WC"] = ('E', 1.45m),
        ["E"] = ('E', 1.40m),
        ["N"] = ('E', 1.35m),
        ["SE"] = ('E', 1.35m),
        ["SW"] = ('D', 1.30m),
        ["W"] = ('D', 1.30m),
        ["NW"] = ('D', 1.30m),
        ["M"] = ('D', 1.25m),
        ["B"] = ('D', 1.22m),
        ["L"] = ('D', 1.24m),
        ["LS"] = ('C', 1.12m),
        ["S"] = ('C', 1.08m),
        ["NG"] = ('C', 1.06m),
        ["BS"] = ('C', 1.05m),
        ["HU"] = ('C', 1.15m),
        ["YO"] = ('C', 1.10m),
        ["CF"] = ('C', 1.04m),
        ["G"] = ('C', 1.12m),
        ["EH"] = ('B', 0.98m),
        ["OX"] = ('B', 0.96m),
        ["CB"] = ('B', 0.95m),
        ["EX"] = ('B', 0.92m),
        ["TR"] = ('A', 0.88m),
        ["IV"] = ('A', 0.85m),
        ["AB"] = ('A', 0.87m),
        ["LD"] = ('A', 0.84m),
        ["HG"] = ('A', 0.90m),
    };

    public static (char Band, decimal Factor) AreaFactor(string postcodeArea) =>
        AreaBands.TryGetValue(postcodeArea, out var f) ? f : ('B', 1.00m);

    public static decimal PropertyFactor(PropertyType type) => type switch
    {
        PropertyType.Detached => 1.10m,
        PropertyType.SemiDetached => 1.00m,
        PropertyType.Terraced => 0.95m,
        PropertyType.Flat => 0.85m,
        PropertyType.Bungalow => 0.97m,
        _ => throw new ArgumentOutOfRangeException(nameof(type), type, null),
    };

    public static decimal AgeFactor(int yearBuilt) => yearBuilt switch
    {
        < 1919 => 1.18m,
        < 1945 => 1.08m,
        < 2000 => 1.00m,
        _ => 0.94m,
    };

    public static decimal FloodFactor(FloodRisk risk) => risk switch
    {
        FloodRisk.Low => 1.00m,
        FloodRisk.Medium => 1.20m,
        FloodRisk.High => 1.55m,
        _ => throw new ArgumentOutOfRangeException(nameof(risk), risk, null),
    };

    public static decimal VoluntaryExcessDiscount(Money excess) => excess.Pence switch
    {
        0 => 0m,
        10_000 => 0.03m,
        25_000 => 0.06m,
        50_000 => 0.11m,
        100_000 => 0.17m,
        _ => throw new ArgumentOutOfRangeException(nameof(excess), excess, "Unsupported voluntary excess."),
    };

    /// <summary>No-claims discount by claim-free years, capped at five years.</summary>
    public static decimal NoClaimsDiscount(int years) => Math.Clamp(years, 0, 9) switch
    {
        0 => 0m,
        1 => 0.10m,
        2 => 0.20m,
        3 => 0.25m,
        4 => 0.30m,
        _ => 0.35m,
    };

    /// <summary>Compulsory excess by peril; escape of water and subsidence carry higher excesses.</summary>
    public static Money CompulsoryExcess(Peril peril) => peril switch
    {
        Peril.EscapeOfWater => Money.FromPounds(350),
        Peril.Subsidence => Money.FromPounds(1000),
        _ => Money.FromPounds(100),
    };
}

/// <summary>Underwriting rules and the rating algorithm. Pure: same inputs, same premium.</summary>
public static class PremiumCalculator
{
    public static UnderwritingResult Underwrite(RiskAddress risk, Cover cover, int noClaimsYears, RateTable rates)
    {
        ArgumentNullException.ThrowIfNull(risk);
        ArgumentNullException.ThrowIfNull(cover);
        ArgumentNullException.ThrowIfNull(rates);

        var declines = new List<string>();
        if (cover.HasBuildings && cover.BuildingsSumInsured > rates.MaxBuildingsSumInsured)
        {
            declines.Add($"Buildings sum insured above {rates.MaxBuildingsSumInsured} needs our high-net-worth team.");
        }

        if (cover.HasBuildings && cover.BuildingsSumInsured < rates.MinBuildingsSumInsured)
        {
            declines.Add($"Buildings sum insured below {rates.MinBuildingsSumInsured} is unlikely to cover a rebuild.");
        }

        if (cover.ContentsSumInsured > rates.MaxContentsSumInsured)
        {
            declines.Add($"Contents sum insured above {rates.MaxContentsSumInsured} needs a specialist valuation.");
        }

        if (risk.FloodRisk == FloodRisk.High && risk.YearBuilt >= 2009 && cover.HasBuildings)
        {
            // Homes built since 2009 are excluded from Flood Re, so high-risk new builds are declined.
            declines.Add("Homes built from 2009 in a high flood-risk area are outside Flood Re and cannot be covered.");
        }

        return declines.Count > 0
            ? new UnderwritingResult(false, declines, null)
            : new UnderwritingResult(true, [], Rate(risk, cover, noClaimsYears, rates));
    }

    public static PremiumBreakdown Rate(RiskAddress risk, Cover cover, int noClaimsYears, RateTable rates)
    {
        ArgumentNullException.ThrowIfNull(risk);
        ArgumentNullException.ThrowIfNull(cover);
        ArgumentNullException.ThrowIfNull(rates);

        var steps = new List<RatingStep>();
        var (band, areaFactor) = RateTable.AreaFactor(risk.PostcodeArea);
        var total = Money.Zero;

        if (cover.HasBuildings)
        {
            var buildings = cover.BuildingsSumInsured.Times(rates.BuildingsRatePerThousand / 1000m);
            steps.Add(new("Buildings base rate", rates.BuildingsRatePerThousand, buildings));
            buildings = Apply(steps, buildings, $"Area band {band} ({risk.PostcodeArea})", areaFactor);
            buildings = Apply(steps, buildings, $"Property type {risk.PropertyType}", RateTable.PropertyFactor(risk.PropertyType));
            buildings = Apply(steps, buildings, $"Built {risk.YearBuilt}", RateTable.AgeFactor(risk.YearBuilt));
            buildings = Apply(steps, buildings, $"Flood risk {risk.FloodRisk}", RateTable.FloodFactor(risk.FloodRisk));
            total += buildings;
        }

        if (cover.HasContents)
        {
            var contents = cover.ContentsSumInsured.Times(rates.ContentsRatePerThousand / 1000m);
            steps.Add(new("Contents base rate", rates.ContentsRatePerThousand, contents));
            contents = Apply(steps, contents, $"Area band {band} ({risk.PostcodeArea})", areaFactor);
            contents = Apply(steps, contents, $"Bedrooms {risk.Bedrooms}", 1m + (0.04m * Math.Max(0, risk.Bedrooms - 2)));
            total += contents;
        }

        steps.Add(new("Sections combined", 1m, total));
        if (cover.AccidentalDamage)
        {
            total = Apply(steps, total, "Accidental damage", 1.12m);
        }

        total = Apply(steps, total, $"Voluntary excess {cover.VoluntaryExcess}", 1m - RateTable.VoluntaryExcessDiscount(cover.VoluntaryExcess));
        total = Apply(steps, total, $"No-claims discount ({noClaimsYears} years)", 1m - RateTable.NoClaimsDiscount(noClaimsYears));
        if (total < rates.MinimumNetPremium)
        {
            total = rates.MinimumNetPremium;
            steps.Add(new("Minimum premium applied", 1m, total));
        }

        return PremiumBreakdown.FromNet(total, steps);
    }

    private static Money Apply(List<RatingStep> steps, Money amount, string description, decimal factor)
    {
        var result = amount.Times(factor);
        steps.Add(new(description, factor, result));
        return result;
    }
}

/// <summary>Day-count arithmetic for an insurance term (inclusive of both the first and last day).</summary>
public static class Term
{
    public static int DaysInclusive(DateOnly from, DateOnly to) => to.DayNumber - from.DayNumber + 1;

    /// <summary>The first term ends the day before the anniversary, so a 2028 term has 366 days.</summary>
    public static DateOnly ExpiryFor(DateOnly inception) => inception.AddYears(1).AddDays(-1);

    /// <summary>The share of an annual amount for the days from <paramref name="from"/> to expiry.</summary>
    public static Money ProRata(Money annual, DateOnly from, DateOnly inception, DateOnly expiry)
    {
        if (from < inception || from > expiry)
        {
            throw new ArgumentOutOfRangeException(nameof(from), from, "Date must fall within the term.");
        }

        var remaining = DaysInclusive(from, expiry);
        var total = DaysInclusive(inception, expiry);
        return annual.Times((decimal)remaining / total);
    }
}
