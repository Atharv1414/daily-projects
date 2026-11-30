using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Options;
using PolicyStore.Application.Policies;
using PolicyStore.Application.Serialization;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Application.Seeding;

/// <summary>A clock the simulator moves forward, so seeded events carry realistic recorded-at times.</summary>
public sealed class SimulationClock(DateTimeOffset start) : TimeProvider
{
    public DateTimeOffset Now { get; set; } = start;

    public override DateTimeOffset GetUtcNow() => Now;
}

public sealed record SimulationReport(int Policies, int Commands, int Accepted, int Rejected, IReadOnlyDictionary<string, int> RejectionsByCode, TimeSpan Elapsed);

/// <summary>
/// Generates a year of a home-insurance book: quotes, binds, mid-term changes, claims, cancellations and
/// renewals, each sent through the real command path at its own simulated time. Quotes arrive over
/// <c>days</c>; each policy then plays out its first term and renewal, so the book spans about two years. Some commands are refused
/// by the rules on purpose (a cancellation with an open claim, say), which is what real traffic looks like.
/// </summary>
public static class PortfolioSimulator
{
    private static readonly string[] Postcodes =
    [
        "LS6 2AB", "LS17 5DT", "M20 4WZ", "M14 6HP", "B13 9QA", "S10 2TN", "NG7 1FX", "BS6 6AH", "HU5 3QJ", "YO10 5DD",
        "SW11 6PB", "SE22 8LR", "N16 7UX", "E17 9JA", "NW3 2QD", "CF10 3NB", "G12 8QQ", "EH9 1AB", "OX4 1EZ", "CB1 2LA",
        "EX4 4QJ", "TR1 2HE", "IV2 3HQ", "AB15 5PA", "HG1 2RS", "L17 8XE", "SL4 1QF", "GU1 4LX", "RG1 8DA", "PL4 6AB",
    ];

    private static readonly string[] FirstNames =
        ["Amira", "Ben", "Chloe", "Dev", "Eilidh", "Femi", "Grace", "Hamza", "Isla", "Jack", "Kiran", "Lowri", "Mohammed", "Niamh", "Olu", "Priya", "Rhys", "Siobhan", "Tom", "Zara"];

    private static readonly string[] Surnames =
        ["Ahmed", "Brown", "Clarke", "Davies", "Evans", "Fraser", "Gill", "Hughes", "Iqbal", "Jones", "Khan", "Lewis", "MacLeod", "Nowak", "Okafor", "Patel", "Roberts", "Singh", "Taylor", "Walsh"];

    private sealed record Planned(DateTimeOffset At, int Policy, IPolicyCommand Command, int Sequence);

    public static async Task<SimulationReport> RunAsync(SqliteDatabase database, int policies, int seed, DateTimeOffset start, int days = 365, CancellationToken ct = default)
    {
        var sw = System.Diagnostics.Stopwatch.StartNew();
        var clock = new SimulationClock(start);
        var store = new SqliteEventStore(database, clock);
        var options = Options.Create(new PolicyStoreOptions());
        var service = new PolicyService(store, EventSerializer.Default, clock, options, NullLogger<PolicyService>.Instance);
        var rng = new Random(seed);
        var plan = new List<Planned>();
        var seq = 0;

        for (var i = 0; i < policies; i++)
        {
            var quoteAt = start.AddMinutes(rng.Next(0, days * 24 * 60));
            plan.Add(new(quoteAt, i, RandomQuote(rng, DateOnly.FromDateTime(quoteAt.UtcDateTime)), seq++));
            if (rng.NextDouble() > 0.74)
            {
                continue;
            }

            var bindAt = quoteAt.AddHours(rng.Next(1, 24 * 8));
            var inception = DateOnly.FromDateTime(bindAt.UtcDateTime).AddDays(rng.Next(0, 31));
            plan.Add(new(bindAt, i, new BindPolicy(inception, rng.NextDouble() < 0.62 ? PaymentPlan.Monthly : PaymentPlan.Annual), seq++));
            var inceptionAt = new DateTimeOffset(inception.ToDateTime(new TimeOnly(9, 0)), TimeSpan.Zero);

            if (rng.NextDouble() < 0.22)
            {
                var at = inceptionAt.AddDays(rng.Next(5, 330));
                plan.Add(new(at, i, new AdjustCover(DateOnly.FromDateTime(at.UtcDateTime), RandomCover(rng), null, rng.NextDouble() < 0.5 ? "Extension built" : "Revalued contents"), seq++));
            }

            if (rng.NextDouble() < 0.06)
            {
                var loss = inception.AddDays(rng.Next(3, 330));
                var notifyAt = new DateTimeOffset(loss.ToDateTime(new TimeOnly(10, 0)), TimeSpan.Zero).AddDays(rng.Next(0, 6));
                var peril = (Peril)rng.Next(1, 7);
                plan.Add(new(notifyAt, i, new NotifyClaim(loss, peril, Severity(rng), $"{peril} at the property"), seq++));
                var closeAt = notifyAt.AddDays(rng.Next(10, 70));
                var claimId = $"{PolicyDecider.PolicyNumberFor(PolicyIdFor(seed, i))}-C01";
                plan.Add(new(closeAt, i, rng.NextDouble() < 0.84
                    ? new SettleClaim(claimId, Severity(rng))
                    : new WithdrawClaim(claimId, "Customer chose not to proceed"), seq++));
            }

            if (rng.NextDouble() < 0.08)
            {
                var at = inceptionAt.AddDays(rng.Next(1, 340));
                plan.Add(new(at, i, new CancelPolicy(DateOnly.FromDateTime(at.UtcDateTime), rng.NextDouble() < 0.5 ? "Sold the property" : "Found cheaper cover"), seq++));
            }
            else if (rng.NextDouble() < 0.86)
            {
                var expiry = Term.ExpiryFor(inception);
                plan.Add(new(new DateTimeOffset(expiry.AddDays(-rng.Next(2, 21)).ToDateTime(new TimeOnly(8, 0)), TimeSpan.Zero), i, new RenewPolicy(), seq++));
            }
        }

        var accepted = 0;
        var rejected = new Dictionary<string, int>(StringComparer.Ordinal);
        var executed = 0;
        foreach (var step in plan.OrderBy(p => p.At).ThenBy(p => p.Sequence))
        {
            clock.Now = step.At;
            executed++;
            try
            {
                var context = new CommandContext("simulator", $"sim-{seed}-{step.Sequence}");
                _ = step.Command is QuotePolicy q
                    ? await service.ExecuteAsync(PolicyIdFor(seed, step.Policy), q, context, ct).ConfigureAwait(false)
                    : await service.ExecuteAsync(PolicyIdFor(seed, step.Policy), step.Command, context, ct).ConfigureAwait(false);
                accepted++;
            }
            catch (PolicyRuleException ex)
            {
                rejected[ex.Code] = rejected.GetValueOrDefault(ex.Code) + 1;
            }
            catch (PolicyNotFoundException)
            {
                rejected["not-found"] = rejected.GetValueOrDefault("not-found") + 1;
            }
        }

        return new SimulationReport(policies, executed, accepted, executed - accepted, rejected, sw.Elapsed);
    }

    /// <summary>Stable ids per (seed, index), so a rerun with the same seed is idempotent.</summary>
    public static Guid PolicyIdFor(int seed, int index)
    {
        Span<byte> bytes = stackalloc byte[16];
        BitConverter.TryWriteBytes(bytes, index);
        BitConverter.TryWriteBytes(bytes[4..], seed);
        BitConverter.TryWriteBytes(bytes[8..], 0x5EED_1E55_0000_0001L);
        return new Guid(bytes);
    }

    public static QuotePolicy RandomQuote(Random rng, DateOnly today)
    {
        ArgumentNullException.ThrowIfNull(rng);
        var name = $"{FirstNames[rng.Next(FirstNames.Length)]} {Surnames[rng.Next(Surnames.Length)]}";
        var type = (PropertyType)rng.Next(0, 5);
        var built = rng.NextDouble() switch { < 0.18 => rng.Next(1860, 1919), < 0.32 => rng.Next(1919, 1945), < 0.78 => rng.Next(1945, 2000), _ => rng.Next(2000, 2026) };
        var flood = rng.NextDouble() switch { < 0.86 => FloodRisk.Low, < 0.96 => FloodRisk.Medium, _ => FloodRisk.High };
        var risk = new RiskAddress(Postcodes[rng.Next(Postcodes.Length)], type, built, type == PropertyType.Flat ? rng.Next(1, 3) : rng.Next(2, 6), flood);
        var dob = today.AddYears(-rng.Next(19, 85)).AddDays(-rng.Next(0, 365));
        return new QuotePolicy(new PolicyHolder(name, dob, $"{name.Replace(' ', '.').ToLowerInvariant()}@example.co.uk"), risk, RandomCover(rng), rng.Next(0, 10));
    }

    /// <summary>Claim sizes are right-skewed: log-normal with a median of about £1,900 and a long tail.</summary>
    private static Money Severity(Random rng)
    {
        var normal = Math.Sqrt(-2 * Math.Log(1 - rng.NextDouble())) * Math.Cos(2 * Math.PI * rng.NextDouble());
        return Money.FromPounds(Math.Round((decimal)Math.Min(60_000, Math.Exp(7.55 + (0.95 * normal))), 0));
    }

    private static Cover RandomCover(Random rng)
    {
        var withBuildings = rng.NextDouble() < 0.8;
        var buildings = withBuildings ? Money.FromPounds(rng.Next(9, 90) * 5_000m) : Money.Zero;
        var contents = rng.NextDouble() < 0.9 || !withBuildings ? Money.FromPounds(rng.Next(10, 80) * 1_000m) : Money.Zero;
        var excess = Cover.AllowedVoluntaryExcess[rng.Next(Cover.AllowedVoluntaryExcess.Length)];
        return new Cover(buildings, contents, excess, rng.NextDouble() < 0.35);
    }
}
