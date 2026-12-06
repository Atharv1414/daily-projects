namespace MobileRating.Domain;

/// <summary>Inclusive allowances per billing cycle. <see cref="Unlimited"/> (-1) means no limit.</summary>
public sealed record Allowances(int Minutes, int Texts, long DataMb)
{
    public const int Unlimited = -1;

    public bool UnlimitedMinutes => Minutes == Unlimited;

    public bool UnlimitedTexts => Texts == Unlimited;

    public bool UnlimitedData => DataMb == Unlimited;
}

/// <summary>Out-of-bundle prices in pounds, VAT inclusive (UK consumer pricing).</summary>
public sealed record OutOfBundleRates(
    decimal UkPerMinute,
    decimal UkPerText,
    decimal UkPerMb,
    decimal AccessChargePerMinute,
    decimal PersonalNumberPerMinute,
    decimal IntlZoneAPerMinute,
    decimal IntlZoneBPerMinute,
    decimal IntlPerText,
    decimal EuDailyPass,
    decimal EuFairUseSurchargePerMb,
    decimal RowPerMinute,
    decimal RowPerText,
    decimal RowPerMb);

/// <summary>A tariff plan. Prices are VAT inclusive.</summary>
public sealed record Plan(
    string Code,
    string Name,
    decimal MonthlyFee,
    Allowances Allowances,
    OutOfBundleRates Rates,
    bool EuRoamingIncluded,
    long EuFairUseMb);

/// <summary>A subscriber's rating profile.</summary>
/// <param name="SpendCap">Optional monthly cap on out-of-bundle charges chosen by the customer (Ofcom bill-cap rules).</param>
/// <param name="PremiumOptIn">Premium-rate (09) calls are barred unless the customer has opted in.</param>
public sealed record Subscriber(string Msisdn, string PlanCode, DateOnly JoinedOn, decimal? SpendCap, bool PremiumOptIn);

/// <summary>The fictional operator's current price plans.</summary>
public static class PlanCatalogue
{
    public static readonly OutOfBundleRates StandardRates = new(
        UkPerMinute: 0.55m,
        UkPerText: 0.20m,
        UkPerMb: 0.10m,
        AccessChargePerMinute: 0.55m,
        PersonalNumberPerMinute: 0.65m,
        IntlZoneAPerMinute: 0.45m,
        IntlZoneBPerMinute: 1.25m,
        IntlPerText: 0.30m,
        EuDailyPass: 2.25m,
        EuFairUseSurchargePerMb: 0.0035m,
        RowPerMinute: 1.50m,
        RowPerText: 0.50m,
        RowPerMb: 0.75m);

    public static readonly IReadOnlyList<Plan> All =
    [
        new("KIT-BASIC", "Kittiwake Basic 250", 5.00m, new Allowances(250, 250, 1024), StandardRates, false, 0),
        new("KIT-5GB", "Kittiwake SIM-only 5GB", 8.00m, new Allowances(Allowances.Unlimited, Allowances.Unlimited, 5 * 1024), StandardRates, false, 0),
        new("KIT-30GB", "Kittiwake SIM-only 30GB", 14.00m, new Allowances(Allowances.Unlimited, Allowances.Unlimited, 30 * 1024), StandardRates, true, 15 * 1024),
        new("KIT-UNL", "Kittiwake Unlimited", 25.00m, new Allowances(Allowances.Unlimited, Allowances.Unlimited, Allowances.Unlimited), StandardRates, true, 50 * 1024),
    ];

    public static Plan? Find(string code) => All.FirstOrDefault(p => p.Code == code);
}
