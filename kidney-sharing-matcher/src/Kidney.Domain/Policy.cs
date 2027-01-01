using System.Collections.Immutable;

namespace Kidney.Domain;

/// <summary>One thing a set of exchanges can be measured by. Higher is always better.</summary>
public enum Goal
{
    /// <summary>Two-way exchanges, plus three-ways with a two-way inside.</summary>
    EffectivePairs,
    Transplants,
    FewerThreeWays,
    BackArcs,
    Score,
}

/// <summary>Goals in strict order: a later goal never costs anything on an earlier one.</summary>
public sealed record Policy(string Name, ImmutableArray<Goal> Goals)
{
    /// <summary>The order used by the UK scheme, as published by Manlove and O'Malley.</summary>
    public static Policy Uk { get; } = new("uk",
        [Goal.EffectivePairs, Goal.Transplants, Goal.FewerThreeWays, Goal.BackArcs, Goal.Score]);

    /// <summary>The obvious alternative: as many transplants as possible on paper.</summary>
    public static Policy MostTransplants { get; } = new("most-transplants", [Goal.Transplants, Goal.Score]);

    public static Policy Named(string name) => name switch
    {
        "uk" => Uk,
        "most-transplants" => MostTransplants,
        _ => throw new KidneyException("unknown-policy", $"There is no policy called '{name}'."),
    };

    public static long ValueOf(Goal goal, Exchange exchange)
    {
        ArgumentNullException.ThrowIfNull(exchange);
        return goal switch
        {
            Goal.EffectivePairs => exchange.IsEffectivePair ? 1 : 0,
            Goal.Transplants => exchange.Size,
            Goal.FewerThreeWays => exchange.Size == 3 ? -1 : 0,
            Goal.BackArcs => exchange.BackArcs,
            Goal.Score => exchange.Weight,
            _ => throw new ArgumentOutOfRangeException(nameof(goal)),
        };
    }
}
