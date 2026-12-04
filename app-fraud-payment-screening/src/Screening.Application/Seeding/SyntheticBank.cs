using Screening.Application.Persistence;
using Screening.Application.Pipeline;
using Screening.Domain;

namespace Screening.Application.Seeding;

public sealed record SyntheticCustomer(long Id, string Name, AccountRef Account, int BirthYear, bool Vulnerable);

/// <summary>A generated payment with its ground truth: <see cref="Typology"/> is null for genuine payments.</summary>
public sealed record LabelledPayment(DateTimeOffset At, PaymentRequest Request, string? Typology, int? VictimCase)
{
    public bool IsScam => Typology is not null;
}

/// <summary>
/// Deterministic synthetic bank: customers with habitual payees and lognormal amounts, genuine new payees (the main
/// source of false positives), name typos, and five scam typologies with UK-typical shapes: safe-account
/// impersonation, HMRC impersonation, investment, romance (escalating) and purchase scams through shared mule
/// accounts (fan-in). The first <c>warmupDays</c> are genuine only, so profiles exist before scams start.
/// </summary>
public sealed class SyntheticBank
{
    public const string OurPsp = "Fernhill Bank";

    private static readonly string[] Forenames =
    [
        "Oliver", "Amelia", "George", "Isla", "Harry", "Ava", "Noah", "Mia", "Jack", "Ivy", "Leo", "Freya", "Arthur", "Lily",
        "Muhammad", "Grace", "Oscar", "Sophia", "Charlie", "Evie", "Thomas", "Aisha", "Rhys", "Siobhan", "Priya", "Kwame",
        "Margaret", "Derek", "Brenda", "Graham", "Hamish", "Niamh", "Eilidh", "Tomasz", "Zofia", "Ade", "Chloe", "Owen",
    ];

    private static readonly string[] Surnames =
    [
        "Smith", "Jones", "Taylor", "Brown", "Williams", "Wilson", "Johnson", "Davies", "Patel", "Robinson", "Wright",
        "Thompson", "Evans", "Walker", "White", "Roberts", "Green", "Hall", "Khan", "Hughes", "Lewis", "Edwards",
        "O'Neill", "MacDonald", "Nowak", "Okafor", "Begum", "Clarke", "Price", "Morgan", "Campbell", "Fraser",
    ];

    private static readonly string[] Businesses =
    [
        "Brightwater Energy", "Calder Valley Water", "Northern Fibre", "Kestrel Lettings", "Holloway Builders",
        "Mere Green Dental", "Thistle Insurance Services", "Penrose Motors", "Ashdown Council Tax", "Lark Rise Nursery",
        "Corbel Kitchens", "Pennine Plumbing", "Riverside Vets", "Swale Solicitors", "Harbour Gym",
    ];

    private static readonly string[] Psps = ["Northgate Bank", "Pennine Building Society", "Calder Digital", "Severn Mutual", "Tamar Bank"];

    private static readonly string[] GenuineReferences = ["RENT", "BIRTHDAY", "DINNER", "INVOICE", "CAR", "HOLIDAY", "DEPOSIT", "BILLS", "LOAN", ""];

    private readonly Random _rng;
    private readonly DateTimeOffset _start;
    private readonly List<DirectoryAccountRow> _directory = [];
    private readonly List<LabelledPayment> _payments = [];
    private readonly Dictionary<long, List<(DirectoryAccountRow Account, double MedianPounds)>> _habits = [];
    private readonly List<DirectoryAccountRow> _spareGenuine = [];
    private int _accountSeq;
    private int _keySeq;
    private int _victimSeq;

    public IReadOnlyList<SyntheticCustomer> Customers { get; }

    public IReadOnlyList<DirectoryAccountRow> Directory => _directory;

    /// <summary>All payments in time order.</summary>
    public IReadOnlyList<LabelledPayment> Payments => _payments;

    public DateTimeOffset Start => _start;

    private SyntheticBank(int customers, int days, int warmupDays, int seed, DateTimeOffset start)
    {
        _rng = new Random(seed);
        _start = start;
        Customers = [.. Enumerable.Range(1, customers).Select(MakeCustomer)];
        foreach (var c in Customers)
        {
            _directory.Add(new DirectoryAccountRow { SortCode = c.Account.SortCode, AccountNumber = c.Account.AccountNumber, HolderName = c.Name, Kind = AccountKind.Personal, Psp = OurPsp });
        }

        var businesses = Businesses.Select(b => NewAccount(b + " Ltd", AccountKind.Business)).ToList();
        for (var i = 0; i < customers * 2; i++)
        {
            _spareGenuine.Add(NewAccount(PersonName(), AccountKind.Personal));
        }

        foreach (var c in Customers)
        {
            var habits = new List<(DirectoryAccountRow, double)>();
            for (var i = 0; i < _rng.Next(2, 5); i++)
            {
                habits.Add((businesses[_rng.Next(businesses.Count)], LogNormal(60, 0.6)));
            }

            for (var i = 0; i < _rng.Next(1, 3); i++)
            {
                habits.Add((TakeSpare(), LogNormal(120, 0.9)));
            }

            _habits[c.Id] = habits;
        }

        GenerateGenuine(days);
        GenerateScams(days, warmupDays);
        _payments.Sort((a, b) => a.At.CompareTo(b.At));
    }

    public static SyntheticBank Generate(int customers = 2_000, int days = 90, int warmupDays = 30, int seed = 42, DateTimeOffset? start = null) =>
        new(customers, days, warmupDays, seed, start ?? new DateTimeOffset(2026, 6, 1, 0, 0, 0, TimeSpan.Zero));

    private SyntheticCustomer MakeCustomer(int id)
    {
        var birthYear = 1936 + (int)Math.Round(Math.Clamp(Normal(45, 18), 0, 69));
        var vulnerable = birthYear <= 1951 || _rng.NextDouble() < 0.03;
        var account = new AccountRef("401276", (10_000_000 + id).ToString(System.Globalization.CultureInfo.InvariantCulture));
        return new SyntheticCustomer(id, PersonName(), account, birthYear, vulnerable);
    }

    private void GenerateGenuine(int days)
    {
        foreach (var c in Customers)
        {
            var habits = _habits[c.Id];
            for (var day = 0; day < days; day++)
            {
                var count = Poisson(0.3);
                for (var k = 0; k < count; k++)
                {
                    DirectoryAccountRow payee;
                    double amount;
                    if (_rng.NextDouble() < 0.06)
                    {
                        // A genuine new payee: a tradesperson, a friend, a car from a private seller.
                        payee = TakeSpare();
                        amount = _rng.NextDouble() < 0.1 ? LogNormal(3_500, 0.6) : LogNormal(150, 1.0);
                        habits.Add((payee, amount));
                    }
                    else
                    {
                        var habit = habits[_rng.Next(habits.Count)];
                        payee = habit.Account;
                        amount = habit.MedianPounds * Math.Exp(Normal(0, 0.35));
                    }

                    var at = DayTime(day, nightChance: 0.02);
                    var reference = GenuineReferences[_rng.Next(GenuineReferences.Length)];
                    Add(at, c, payee, TypedName(payee.HolderName), amount, reference, newDevice: _rng.NextDouble() < 0.02, typology: null, victim: null);
                }
            }
        }
    }

    private void GenerateScams(int days, int warmupDays)
    {
        if (warmupDays >= days - 1)
        {
            return; // history-only bank, for seeding a demo database
        }

        var mules = Enumerable.Range(0, Math.Max(12, Customers.Count / 150)).Select(_ => NewAccount(PersonName(), AccountKind.Personal)).ToList();
        var victims = Customers.OrderBy(_ => _rng.Next()).Take(Math.Max(10, Customers.Count / 60)).ToList();
        var purchaseCampaigns = new List<(DirectoryAccountRow Mule, int Day)>();

        foreach (var victim in victims)
        {
            var day = _rng.Next(warmupDays, days - 1);
            var victimCase = ++_victimSeq;
            var mule = mules[_rng.Next(mules.Count)];
            switch (_rng.Next(5))
            {
                case 0:
                    // Safe-account: "your account is compromised, move it to this account in your name".
                    for (int i = 0, n = _rng.Next(1, 4); i < n; i++)
                    {
                        var typed = _rng.NextDouble() < 0.7 ? victim.Name : mule.HolderName;
                        var reference = Pick(["SAFE ACCOUNT", "SAVINGS", "", "TRANSFER"]);
                        Add(DayTime(day, 0.05).AddMinutes(i * _rng.Next(5, 40)), victim, mule, typed, LogNormal(6_000, 0.7), reference, _rng.NextDouble() < 0.5, "safe_account", victimCase);
                    }

                    break;
                case 1:
                    // HMRC impersonation: a "tax debt" to settle today, payee typed as HMRC.
                    for (int i = 0, n = _rng.Next(1, 3); i < n; i++)
                    {
                        Add(DayTime(day, 0.02).AddMinutes(i * 25), victim, mule, Pick(["HMRC", "HM Revenue", mule.HolderName]), LogNormal(1_600, 0.5), Pick(["HMRC", "TAX", "TAX REFUND", ""]), false, "hmrc_impersonation", victimCase);
                    }

                    break;
                case 2:
                    // Investment: growing deposits into a "platform" over weeks.
                    var amount = LogNormal(300, 0.4);
                    for (int i = 0, n = _rng.Next(3, 7); i < n && day < days; i++, day += _rng.Next(2, 7))
                    {
                        Add(DayTime(day, 0.05), victim, mule, mule.HolderName, amount, Pick(["INVESTMENT", "CRYPTO", "TOP UP", "", ""]), false, "investment", victimCase);
                        amount *= 1.4 + _rng.NextDouble();
                    }

                    break;
                case 3:
                    // Romance: smaller, rising requests over weeks to someone the victim trusts.
                    var ask = LogNormal(150, 0.4);
                    for (int i = 0, n = _rng.Next(3, 8); i < n && day < days; i++, day += _rng.Next(3, 9))
                    {
                        Add(DayTime(day, 0.08), victim, mule, mule.HolderName, ask, Pick(["FLIGHTS", "MEDICAL", "LOAN", "VISA", ""]), false, "romance", victimCase);
                        ask *= 1.2 + (0.6 * _rng.NextDouble());
                    }

                    break;
                default:
                    // Purchase: a deposit for something that does not exist, through a mule that many victims pay.
                    if (purchaseCampaigns.Count == 0 || _rng.NextDouble() < 0.35)
                    {
                        purchaseCampaigns.Add((NewAccount(PersonName(), AccountKind.Personal), day));
                    }

                    var campaign = purchaseCampaigns[_rng.Next(purchaseCampaigns.Count)];
                    var when = DayTime(Math.Min(days - 1, campaign.Day), 0.03).AddHours(_rng.Next(0, 20));
                    Add(when, victim, campaign.Mule, campaign.Mule.HolderName, LogNormal(350, 0.6), Pick(["DEPOSIT", "TICKETS", "PUPPY", "CAMPERVAN", ""]), false, "purchase", victimCase);
                    break;
            }
        }
    }

    private void Add(DateTimeOffset at, SyntheticCustomer from, DirectoryAccountRow to, string typedName, double pounds, string reference, bool newDevice, string? typology, int? victim)
    {
        var amount = Money.FromPounds(Math.Round((decimal)Math.Clamp(pounds, 1, 250_000), 2));
        var request = new PaymentRequest(
            from.Id, $"k{++_keySeq}", new AccountRef(to.SortCode, to.AccountNumber), typedName, to.Kind, amount, reference,
            _rng.NextDouble() < 0.8 ? PaymentChannel.Mobile : PaymentChannel.Web, newDevice);
        _payments.Add(new LabelledPayment(at, request, typology, victim));
    }

    private DirectoryAccountRow NewAccount(string holder, AccountKind kind)
    {
        var psp = Psps[_rng.Next(Psps.Length)];
        var sort = (200_000 + (Array.IndexOf(Psps, psp) * 10_000) + _rng.Next(0, 9_999)).ToString(System.Globalization.CultureInfo.InvariantCulture);
        var account = (50_000_000 + ++_accountSeq).ToString(System.Globalization.CultureInfo.InvariantCulture);
        var row = new DirectoryAccountRow { SortCode = sort, AccountNumber = account, HolderName = holder, Kind = kind, Psp = psp };
        _directory.Add(row);
        return row;
    }

    private DirectoryAccountRow TakeSpare()
    {
        if (_spareGenuine.Count == 0)
        {
            return NewAccount(PersonName(), AccountKind.Personal);
        }

        var i = _rng.Next(_spareGenuine.Count);
        var row = _spareGenuine[i];
        _spareGenuine.RemoveAt(i);
        return row;
    }

    /// <summary>What a payer actually types: mostly right, sometimes an initial or a typo.</summary>
    private string TypedName(string holder)
    {
        var roll = _rng.NextDouble();
        var parts = holder.Split(' ');
        if (roll < 0.82 || parts.Length < 2)
        {
            return holder;
        }

        if (roll < 0.92)
        {
            return $"{parts[0][0]} {string.Join(' ', parts.Skip(1))}";
        }

        var chars = holder.ToCharArray();
        var at = _rng.Next(1, chars.Length - 1);
        (chars[at], chars[at - 1]) = (chars[at - 1], chars[at]);
        return new string(chars);
    }

    private string PersonName() => $"{Forenames[_rng.Next(Forenames.Length)]} {Surnames[_rng.Next(Surnames.Length)]}";

    private DateTimeOffset DayTime(int day, double nightChance)
    {
        var hour = _rng.NextDouble() < nightChance ? _rng.Next(0, 6) : _rng.Next(7, 23);
        return _start.AddDays(day).AddHours(hour).AddMinutes(_rng.Next(60)).AddSeconds(_rng.Next(60));
    }

    private string Pick(string[] options) => options[_rng.Next(options.Length)];

    private double Normal(double mean, double sd)
    {
        var u1 = 1.0 - _rng.NextDouble();
        var u2 = _rng.NextDouble();
        return mean + (sd * Math.Sqrt(-2.0 * Math.Log(u1)) * Math.Cos(2 * Math.PI * u2));
    }

    private double LogNormal(double median, double sigma) => median * Math.Exp(Normal(0, sigma));

    private int Poisson(double lambda)
    {
        var limit = Math.Exp(-lambda);
        var k = 0;
        var p = _rng.NextDouble();
        while (p > limit)
        {
            k++;
            p *= _rng.NextDouble();
        }

        return k;
    }
}
