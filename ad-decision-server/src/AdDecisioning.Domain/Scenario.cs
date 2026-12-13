using System.Globalization;

namespace AdDecisioning.Domain;

/// <summary>
/// Kestrelview+, a fictional UK ad-funded streaming service: its campaign book for one week in
/// December 2026 and a seeded generator of ad requests that follows the viewing curve.
/// </summary>
public static class Kestrelview
{
    public static readonly string[] Regions =
    [
        "London", "South East", "Midlands", "North West", "Yorkshire", "North East",
        "South West", "East", "Wales", "Scotland", "Northern Ireland",
    ];

    /// <summary>Population-style weights so London and the Midlands generate more requests than Northern Ireland.</summary>
    private static readonly double[] RegionWeights = [16, 11, 13, 11, 9, 4, 8, 9, 5, 8, 3];

    public static readonly string[] Genres = ["drama", "entertainment", "sport", "news", "kids", "film", "documentary", "reality"];

    private static readonly double[] GenreWeights = [22, 18, 12, 7, 9, 14, 8, 10];

    public static readonly DateTimeOffset WeekStart = new(2026, 12, 7, 0, 0, 0, TimeSpan.Zero);

    public static DateTimeOffset WeekEnd => WeekStart.AddDays(7);

    /// <summary>The campaign book. Goals are sized so that guaranteed lines are achievable but not trivial.</summary>
    public static IReadOnlyList<LineItem> Book(double scale = 1.0)
    {
        long Goal(long n) => Math.Max(1, (long)(n * scale));
        var w0 = WeekStart;
        var w1 = WeekEnd;
        Creative[] C(string id, params int[] lengths) =>
            lengths.Select(l => new Creative($"{id}-{l.ToString(CultureInfo.InvariantCulture)}", l)).ToArray();

        return
        [
            // Sponsorship: first in break, around drama only, tight frequency.
            new("spon-drama-larkfield", "Larkfield Building Society", Tier.Sponsorship, AdCategory.Finance, 4200, Goal(9_000), w0, w1,
                C("lark-ident", 10), new Targeting(Genres: ["drama"]), new FrequencyCap(3, 60), FirstInBreak: true),
            new("spon-sport-brannock", "Brannock Motors", Tier.Sponsorship, AdCategory.Automotive, 4500, Goal(5_000), w0, w1,
                C("bran-ident", 10), new Targeting(Genres: ["sport"]), new FrequencyCap(4, 60), FirstInBreak: true),

            // Guaranteed: contracted goals, paced over the week.
            new("gua-autumn-cars", "Brannock Motors", Tier.Guaranteed, AdCategory.Automotive, 2800, Goal(26_000), w0, w1,
                C("bran-ev", 30, 20), Targeting.Anyone, new FrequencyCap(2, 240)),
            new("gua-xmas-retail", "Haddow & Finch", Tier.Guaranteed, AdCategory.Retail, 2400, Goal(38_000), w0, w1,
                C("hf-gift", 30, 10), Targeting.Anyone, new FrequencyCap(3, 240)),
            new("gua-mobile-lumen", "Lumen Mobile", Tier.Guaranteed, AdCategory.Telecoms, 2600, Goal(22_000), w0, w1,
                C("lumen-5g", 20), new Targeting(Devices: [Device.Mobile, Device.Tablet]), new FrequencyCap(2, 180)),
            new("gua-scot-lager", "Glenmorrow Brewing", Tier.Guaranteed, AdCategory.Alcohol, 2900, Goal(6_000), w0, w1,
                C("glen-lager", 30), new Targeting(Regions: ["Scotland", "North East"]), new FrequencyCap(2, 240)),
            new("gua-travel-ferries", "Saltmarsh Ferries", Tier.Guaranteed, AdCategory.Travel, 2500, Goal(14_000), w0, w1,
                C("salt-sail", 40, 20), new Targeting(Regions: ["Wales", "Northern Ireland", "Scotland", "South West"]), new FrequencyCap(2, 240)),
            new("gua-film-premiere", "Corrigan Pictures", Tier.Guaranteed, AdCategory.Entertainment, 3100, Goal(12_000), w0, w1,
                C("corr-trailer", 60, 30), new Targeting(Genres: ["film", "drama"], StartHour: 18, EndHour: 23), new FrequencyCap(2, 240)),
            new("gua-burger-late", "Otterburn Burgers", Tier.Guaranteed, AdCategory.HfssFood, 2700, Goal(15_000), w0, w1,
                C("otter-stack", 20, 10), Targeting.Anyone, new FrequencyCap(2, 240)),

            // Standard: budget-capped, sold on price.
            new("std-bank-switch", "Northgate Bank", Tier.Standard, AdCategory.Finance, 1900, Goal(40_000), w0, w1,
                C("ng-switch", 30, 15), Targeting.Anyone, new FrequencyCap(3, 360)),
            new("std-bet-football", "Pennant Bet", Tier.Standard, AdCategory.Gambling, 2300, Goal(25_000), w0, w1,
                C("pen-acca", 20), new Targeting(Genres: ["sport"]), new FrequencyCap(2, 240)),
            new("std-gin-gifts", "Fellside Distillery", Tier.Standard, AdCategory.Alcohol, 1700, Goal(18_000), w0, w1,
                C("fell-gin", 30, 10), Targeting.Anyone, new FrequencyCap(2, 240)),
            new("std-grocer-veg", "Marrow Lane Grocers", Tier.Standard, AdCategory.Food, 1500, Goal(45_000), w0, w1,
                C("ml-veg", 20, 10), Targeting.Anyone, new FrequencyCap(4, 360)),
            new("std-choc-advent", "Copperbeck Chocolate", Tier.Standard, AdCategory.HfssFood, 2100, Goal(30_000), w0, w1,
                C("cb-advent", 30, 10), Targeting.Anyone, new FrequencyCap(3, 360)),
            new("std-broadband", "Fibrewell", Tier.Standard, AdCategory.Telecoms, 1600, Goal(35_000), w0, w1,
                C("fw-fibre", 30, 20), new Targeting(Devices: [Device.ConnectedTv, Device.Desktop]), new FrequencyCap(3, 360)),
            new("std-sales-sofa", "Hollins Home", Tier.Standard, AdCategory.Retail, 1400, Goal(50_000), w0, w1,
                C("hh-sale", 40, 20, 10), Targeting.Anyone, new FrequencyCap(4, 360)),
            new("std-city-breaks", "Wayfare Rail Breaks", Tier.Standard, AdCategory.Travel, 1800, Goal(20_000), w0, w1,
                C("wf-city", 30, 15), new Targeting(Regions: ["London", "South East", "East", "Midlands"]), new FrequencyCap(2, 360)),
            new("std-van-lease", "Calder Van Leasing", Tier.Standard, AdCategory.Automotive, 1500, Goal(22_000), w0, w1,
                C("cvl-lease", 20), Targeting.Anyone, new FrequencyCap(2, 360)),
            new("std-panto", "Royal Wychford Theatre", Tier.Standard, AdCategory.Entertainment, 1300, Goal(16_000), w0, w1,
                C("rwt-panto", 20, 10), new Targeting(Regions: ["Midlands", "North West", "Yorkshire"]), new FrequencyCap(3, 360)),
            new("std-pizza-friday", "Dough Republic", Tier.Standard, AdCategory.HfssFood, 1900, Goal(24_000), w0, w1,
                C("dr-pizza", 20, 10), new Targeting(StartHour: 17, EndHour: 2), new FrequencyCap(2, 240)),

            // House: Kestrelview's own promos, unlimited and free, so breaks never go out empty.
            new("house-boxset", "Kestrelview+", Tier.House, AdCategory.Promo, 0, 0, w0, w1,
                C("kv-boxset", 30, 20, 10, 5), Targeting.Anyone),
        ];
    }

    /// <summary>Seeded request stream over the week, following the UK viewing curve.</summary>
    public static IEnumerable<AdRequest> Requests(int count, int seed, int households = 40_000)
    {
        var rng = new Random(seed);
        var curve = TrafficCurve.UkStreaming;
        var hourWeights = Enumerable.Range(0, 24).Select(curve.Share).ToArray();
        var times = new List<DateTimeOffset>(count);
        for (var i = 0; i < count; i++)
        {
            var day = rng.Next(7);
            var hour = Pick(rng, hourWeights);
            var local = WeekStart.AddDays(day).AddHours(hour).AddSeconds(rng.Next(3600));

            // WeekStart is midnight UTC = midnight UK in December (GMT), so no offset is needed.
            times.Add(local);
        }

        times.Sort();
        for (var i = 0; i < count; i++)
        {
            var genreIndex = Pick(rng, GenreWeights);
            var genre = Genres[genreIndex];
            var kids = genre == "kids";
            var rating = kids ? AgeRating.U : (AgeRating)(1 + rng.Next(4));
            var position = rng.NextDouble() < 0.25 ? BreakPosition.PreRoll : BreakPosition.MidRoll;
            var household = ZipfHousehold(rng, households);
            var device = (Device)Pick(rng, [46, 30, 12, 12]);
            var pod = position == BreakPosition.PreRoll ? 30 : (rng.NextDouble() < 0.5 ? 90 : 120);
            yield return new AdRequest(
                $"req-{i.ToString("D7", CultureInfo.InvariantCulture)}",
                $"hh-{household.ToString("D6", CultureInfo.InvariantCulture)}",
                Regions[Pick(rng, RegionWeights)],
                device,
                $"{genre}-{rng.Next(400).ToString(CultureInfo.InvariantCulture)}",
                genre,
                rating,
                kids,
                position,
                pod,
                position == BreakPosition.PreRoll ? 2 : 5,
                times[i]);
        }
    }

    private static int Pick(Random rng, double[] weights)
    {
        var total = weights.Sum();
        var roll = rng.NextDouble() * total;
        for (var i = 0; i < weights.Length; i++)
        {
            roll -= weights[i];
            if (roll < 0)
            {
                return i;
            }
        }

        return weights.Length - 1;
    }

    /// <summary>Heavy viewers are a small share of households: roughly Zipf via inverse-power sampling.</summary>
    private static int ZipfHousehold(Random rng, int households) =>
        Math.Min(households - 1, (int)(households * Math.Pow(rng.NextDouble(), 2.2)));
}
