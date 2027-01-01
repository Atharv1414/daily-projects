using System.Collections.Immutable;
using Kidney.Domain;

namespace Kidney.Application;

/// <summary>
/// Made-up people with roughly British blood groups and plausible tissue types. Frequencies are
/// approximate and are not taken from any patient data.
/// </summary>
public sealed class PoolGenerator
{
    private static readonly (BloodGroup Group, double Share)[] Blood =
        [(BloodGroup.O, 0.47), (BloodGroup.A, 0.40), (BloodGroup.B, 0.095), (BloodGroup.AB, 0.035)];

    private static readonly string[] Centres =
        ["Ashport", "Brackwell", "Carrow", "Dunmere", "Eastholme", "Farrowby", "Glenrae", "Hexley"];

    private readonly Random _random;
    private readonly string _prefix;
    private int _pairs;
    private int _altruists;

    public PoolGenerator(int seed, string prefix = "")
    {
        _random = Seeded(seed);
        _prefix = prefix;
    }

    public IEnumerable<Participant> Pairs(int count)
    {
        for (var i = 0; i < count; i++)
        {
            yield return NextPair();
        }
    }

    public IEnumerable<Participant> Altruists(int count)
    {
        for (var i = 0; i < count; i++)
        {
            _altruists++;
            yield return new Participant(FormattableString.Invariant($"{_prefix}A{_altruists:0000}"), Centre(), NextDonor(), null);
        }
    }

    /// <summary>People come to the scheme because they cannot give directly, so compatible pairs are skipped.</summary>
    private Participant NextPair()
    {
        while (true)
        {
            var recipient = NextRecipient();
            var donor = NextDonor();
            if (Compatibility.IsCompatible(donor, recipient))
            {
                continue;
            }

            _pairs++;
            return new Participant(FormattableString.Invariant($"{_prefix}P{_pairs:0000}"), Centre(), donor, recipient);
        }
    }

    internal Donor NextDonor() => new(NextBlood(), NextTissue(), _random.Next(24, 72));

    private Recipient NextRecipient()
    {
        var tissue = NextTissue();
        var target = _random.NextDouble() switch
        {
            < 0.12 => 0,
            < 0.24 => _random.Next(10, 70),
            < 0.42 => _random.Next(70, 95),
            _ => _random.Next(95, 100),
        };

        // People never make antibodies to antigens they carry themselves.
        var antibodies = AntigenSet.Empty;
        for (var tries = 0; tries < 200 && ReferenceDonors.Sensitisation(antibodies) < target; tries++)
        {
            var locus = (Locus)_random.Next(3);
            antibodies = antibodies.With(NextAntigen(locus)).Without(tissue);
        }

        return new Recipient(NextBlood(), tissue, antibodies, ReferenceDonors.Sensitisation(antibodies));
    }

    private BloodGroup NextBlood()
    {
        var roll = _random.NextDouble();
        foreach (var (group, share) in Blood)
        {
            if ((roll -= share) < 0)
            {
                return group;
            }
        }

        return BloodGroup.O;
    }

    private AntigenSet NextTissue()
    {
        var tissue = AntigenSet.Empty;
        foreach (var locus in Enum.GetValues<Locus>())
        {
            tissue = tissue.With(NextAntigen(locus)).With(NextAntigen(locus));
        }

        return tissue;
    }

    /// <summary>A few antigens are common and most are rare, as in real populations.</summary>
    private AntigenSet NextAntigen(Locus locus)
    {
        var names = AntigenCatalogue.At(locus);
        var at = (int)(names.Length * Math.Pow(_random.NextDouble(), 1.9));
        return AntigenSet.Parse(names[at]);
    }

    private string Centre() => Centres[_random.Next(Centres.Length)];

#pragma warning disable CA5394 // repeatable test data, not a secret
    private static Random Seeded(int seed) => new(seed);
#pragma warning restore CA5394
}

/// <summary>
/// A fixed panel of 10,000 made-up donors. A recipient's sensitisation is the share of the panel that
/// their antibodies rule out.
/// </summary>
public static class ReferenceDonors
{
    private const int Size = 10_000;

    private static readonly Lazy<ImmutableArray<AntigenSet>> Panel = new(() =>
    {
        var generator = new PoolGenerator(20_270_101);
        return [.. Enumerable.Range(0, Size).Select(_ => generator.NextDonor().Tissue)];
    });

    public static int Sensitisation(AntigenSet antibodies) =>
        antibodies.Count == 0 ? 0 : (int)Math.Round(100.0 * Panel.Value.Count(t => t.Overlaps(antibodies)) / Size);
}
