using System.Collections.Immutable;
using System.Text.Json.Serialization;

namespace Kidney.Domain;

/// <summary>
/// A plan together with a proof that no better one exists. The proof is plain integers, so it can be
/// checked without trusting, or even having, the optimiser.
/// </summary>
/// <param name="Fingerprint">The pool this is about.</param>
/// <param name="Chosen">The exchanges selected, each as entry numbers in giving order.</param>
public sealed record Certificate(
    string Fingerprint,
    string Policy,
    ImmutableArray<ImmutableArray<int>> Chosen,
    ImmutableArray<GoalProof> Goals);

/// <param name="Best">The value reached, claimed to be the highest possible given the goals before it.</param>
public sealed record GoalProof(Goal Goal, long Best, ProofNode Proof);

/// <summary>
/// Either a split on whether one donor gives to one recipient, or a leaf whose prices show that nothing
/// better is left.
/// </summary>
[JsonPolymorphic(TypeDiscriminatorPropertyName = "kind")]
[JsonDerivedType(typeof(SplitNode), "split")]
[JsonDerivedType(typeof(PriceNode), "prices")]
public abstract record ProofNode;

/// <param name="Without">No exchange with this gift in it is allowed.</param>
/// <param name="With">The gift goes ahead: one exchange with it must be used, and none that conflicts with it.</param>
public sealed record SplitNode(int From, int To, ProofNode Without, ProofNode With) : ProofNode;

/// <summary>
/// A price for each entry, for some groups of three, for each earlier goal, and for each gift this branch
/// insists on (outermost first), in units of 1/<see cref="Denominator"/>. If every exchange costs at least what it is worth, no set of exchanges is
/// worth more than all the prices added up.
/// </summary>
/// <param name="ShowsImpossible">
/// True when the prices show that no set of exchanges in this branch keeps the earlier goals at all.
/// </param>
public sealed record PriceNode(
    ImmutableArray<long> EntryPrices, ImmutableArray<TrioPrice> TrioPrices, ImmutableArray<long> GoalPrices,
    ImmutableArray<long> GiftPrices, bool ShowsImpossible)
    : ProofNode
{
    public const long Denominator = 1L << 20;
}

/// <summary>
/// Paid by any exchange with at least two of these three people in it. Two such exchanges would have to share
/// somebody, so a plan can hold at most one.
/// </summary>
public sealed record TrioPrice(int A, int B, int C, long Price);
