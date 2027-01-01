using System.Collections.Immutable;
using Kidney.Domain;

namespace Kidney.Optimiser;

/// <summary>A least amount that must be kept: what an earlier goal reached, or a gift a branch insists on.</summary>
internal sealed record Floor(long[] Values, long AtLeast);

/// <summary>
/// Choose exchanges to maximise a value, using each entry at most once and keeping every floor.
/// </summary>
internal sealed record PackingProblem(int Entries, ImmutableArray<Exchange> Exchanges, long[] Values, ImmutableArray<Floor> Floors)
{
    /// <summary>The same problem with nothing to gain: used when only the floors matter.</summary>
    public PackingProblem WithNoValue() => this with { Values = new long[Exchanges.Length] };
}

/// <summary>Which exchanges a branch of the search still allows.</summary>
internal sealed class Decisions(ImmutableArray<Exchange> exchanges)
{
    private readonly int[] _barred = new int[exchanges.Length];

    public bool IsFree(int index) => _barred[index] == 0;

    /// <summary>"This donor does not give to this recipient."</summary>
    public void Forbid(int from, int to, bool undo = false) =>
        Bar(e => e.HasGift(from, to), undo);

    /// <summary>"This donor does give to this recipient", so nothing else may use either of them.</summary>
    public void Reserve(int from, int to, bool undo = false) =>
        Bar(e => (e.Members.Contains(from) || e.Members.Contains(to)) && !e.HasGift(from, to), undo);

    private void Bar(Func<Exchange, bool> which, bool undo)
    {
        for (var c = 0; c < _barred.Length; c++)
        {
            if (which(exchanges[c]))
            {
                _barred[c] += undo ? -1 : 1;
            }
        }
    }
}
