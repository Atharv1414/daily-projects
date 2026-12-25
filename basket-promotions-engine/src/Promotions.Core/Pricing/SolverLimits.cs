namespace Promotions.Core.Pricing;

/// <summary>
/// Choosing the best mix of overlapping offers is NP-hard, so a hostile basket could take for ever. These limits bound
/// the work; when one is hit the engine still answers, and says how far from the best the answer could be.
/// </summary>
/// <param name="BundlesPerOffer">Ways of using one offer to consider.</param>
/// <param name="ComponentWork">Bundle checks allowed per group of connected offers.</param>
/// <param name="ConstrainedNodes">Search nodes allowed when a spend threshold is in play.</param>
public sealed record SolverLimits(int BundlesPerOffer = 20_000, long ComponentWork = 5_000_000, int ConstrainedNodes = 50_000)
{
    public static SolverLimits Default { get; } = new();
}
