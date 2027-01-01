using System.Collections.Immutable;
using System.Numerics;

namespace Kidney.Domain;

public enum Locus
{
    A,
    B,
    DR,
}

/// <summary>
/// The tissue-type antigens this service knows. Each has one bit, so "does this donor carry anything
/// the recipient has antibodies to?" is a single AND.
/// </summary>
public static class AntigenCatalogue
{
    private static readonly string[] ByLocusA =
        ["A1", "A2", "A3", "A11", "A23", "A24", "A25", "A26", "A29", "A30", "A31", "A32", "A33", "A68"];

    private static readonly string[] ByLocusB =
    [
        "B7", "B8", "B13", "B14", "B18", "B27", "B35", "B37", "B38", "B39", "B44", "B45", "B49", "B50", "B51",
        "B52", "B53", "B55", "B57", "B58", "B60", "B61", "B62",
    ];

    private static readonly string[] ByLocusDr =
    [
        "DR1", "DR4", "DR7", "DR8", "DR9", "DR10", "DR11", "DR12", "DR13", "DR14", "DR15", "DR16", "DR17", "DR103",
    ];

    public static ImmutableArray<string> Names { get; } = [.. ByLocusA, .. ByLocusB, .. ByLocusDr];

    private static readonly Dictionary<string, int> Index =
        Names.Select((name, i) => (name, i)).ToDictionary(x => x.name, x => x.i, StringComparer.OrdinalIgnoreCase);

    public static ImmutableArray<string> At(Locus locus) => locus switch
    {
        Locus.A => [.. ByLocusA],
        Locus.B => [.. ByLocusB],
        _ => [.. ByLocusDr],
    };

    internal static ulong MaskOf(Locus locus) => locus switch
    {
        Locus.A => (1UL << ByLocusA.Length) - 1,
        Locus.B => ((1UL << ByLocusB.Length) - 1) << ByLocusA.Length,
        _ => ((1UL << ByLocusDr.Length) - 1) << (ByLocusA.Length + ByLocusB.Length),
    };

    internal static ulong Bit(string antigen) =>
        Index.TryGetValue(antigen.Trim(), out var i)
            ? 1UL << i
            : throw new KidneyException("unknown-antigen", $"'{antigen}' is not a known HLA antigen.");
}

/// <summary>A set of HLA antigens: what a person carries, or what a recipient has antibodies to.</summary>
public readonly record struct AntigenSet(ulong Bits)
{
    public static AntigenSet Empty => default;

    public int Count => BitOperations.PopCount(Bits);

    /// <summary>Reads a space-separated list such as <c>A1 A2 B7 DR15</c>.</summary>
    public static AntigenSet Parse(string text)
    {
        ArgumentNullException.ThrowIfNull(text);
        var bits = 0UL;
        foreach (var part in text.Split([' ', ','], StringSplitOptions.RemoveEmptyEntries))
        {
            bits |= AntigenCatalogue.Bit(part);
        }

        return new AntigenSet(bits);
    }

    /// <summary>Reads a full tissue type: one or two antigens at each of A, B and DR.</summary>
    public static AntigenSet ParseTissueType(string text)
    {
        var set = Parse(text);
        foreach (var locus in Enum.GetValues<Locus>())
        {
            if (set.At(locus).Count is < 1 or > 2)
            {
                throw new KidneyException("bad-tissue-type", $"A tissue type needs one or two antigens at HLA-{locus}.");
            }
        }

        return set;
    }

    public AntigenSet At(Locus locus) => new(Bits & AntigenCatalogue.MaskOf(locus));

    public AntigenSet With(AntigenSet other) => new(Bits | other.Bits);

    public AntigenSet Without(AntigenSet other) => new(Bits & ~other.Bits);

    public bool Overlaps(AntigenSet other) => (Bits & other.Bits) != 0;

    public override string ToString()
    {
        var bits = Bits;
        return string.Join(' ', AntigenCatalogue.Names.Where((_, i) => (bits >> i & 1) == 1));
    }
}
