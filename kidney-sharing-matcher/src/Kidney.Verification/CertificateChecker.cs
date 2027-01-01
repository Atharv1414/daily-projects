using System.Collections.Immutable;
using Kidney.Domain;

namespace Kidney.Verification;

/// <param name="Problem">Empty when the certificate holds.</param>
/// <param name="Inequalities">How many price checks were made.</param>
public sealed record Verdict(bool Holds, string Problem, long Inequalities);

/// <summary>
/// Checks a plan and its proof from the pool alone, in whole numbers. It finds every possible exchange again
/// in the slowest, plainest way, and shares no code with the optimiser.
/// </summary>
public sealed class CertificateChecker
{
    private readonly CompatibilityGraph _graph;
    private readonly List<Ring> _rings = [];
    private readonly Stack<(int From, int To, bool Used)> _assumed = [];
    private ImmutableArray<GoalProof> _goals = [];
    private long _inequalities;

    private CertificateChecker(CompatibilityGraph graph) => _graph = graph;

    private sealed record Ring(int[] Members, string Key, long[] Values);

    public static Verdict Check(CompatibilityGraph graph, Certificate certificate)
    {
        ArgumentNullException.ThrowIfNull(graph);
        ArgumentNullException.ThrowIfNull(certificate);
        var checker = new CertificateChecker(graph);
        try
        {
            checker.Run(certificate);
            return new Verdict(true, string.Empty, checker._inequalities);
        }
        catch (ProofException e)
        {
            return new Verdict(false, e.Message, checker._inequalities);
        }
        catch (KidneyException e)
        {
            return new Verdict(false, e.Message, checker._inequalities);
        }
    }

    private void Run(Certificate certificate)
    {
        Require(certificate.Fingerprint == _graph.Fingerprint(), "The certificate is about a different pool.");
        var policy = Policy.Named(certificate.Policy);
        _goals = certificate.Goals;
        Require(_goals.Select(g => g.Goal).SequenceEqual(policy.Goals), "The goals are not the policy's goals in order.");
        ListRings();

        var used = new bool[_graph.Count];
        var reached = new long[_goals.Length];
        var byKey = _rings.ToDictionary(r => r.Key);
        foreach (var chosen in certificate.Chosen)
        {
            Require(byKey.TryGetValue(KeyOf([.. chosen]), out var ring), "A chosen exchange is not possible.");
            foreach (var member in ring!.Members)
            {
                Require(!used[member], $"{_graph.Participants[member].Id} is in two exchanges.");
                used[member] = true;
            }

            for (var g = 0; g < reached.Length; g++)
            {
                reached[g] += ring.Values[g];
            }
        }

        for (var g = 0; g < _goals.Length; g++)
        {
            Require(reached[g] == _goals[g].Best, $"The plan reaches {reached[g]} for {_goals[g].Goal}, not {_goals[g].Best}.");
            CheckNode(g, _goals[g].Proof);
        }
    }

    private void CheckNode(int goal, ProofNode node)
    {
        switch (node)
        {
            case PriceNode prices:
                CheckPrices(goal, prices);
                break;
            case SplitNode split:
                _assumed.Push((split.From, split.To, Used: false));
                CheckNode(goal, split.Without);
                _assumed.Pop();
                _assumed.Push((split.From, split.To, Used: true));
                CheckNode(goal, split.With);
                _assumed.Pop();
                break;
            default:
                throw new ProofException("The proof has an unknown step.");
        }
    }

    private void CheckPrices(int goal, PriceNode node)
    {
        const long unit = PriceNode.Denominator;
        (int From, int To)[] insisted = [.. _assumed.Reverse().Where(a => a.Used).Select(a => (a.From, a.To))];
        Require(node.EntryPrices.Length == _graph.Count && node.GoalPrices.Length == goal && node.GiftPrices.Length == insisted.Length,
            "The price list is the wrong length.");
        Require(node.EntryPrices.Concat(node.GoalPrices).Concat(node.GiftPrices).All(p => p >= 0), "A price is negative.");
        Require(node.TrioPrices.All(t => t.Price >= 0 && t.A != t.B && t.B != t.C && t.A != t.C), "A group of three is malformed.");
        var counts = node.ShowsImpossible ? 0 : 1;
        foreach (var ring in _rings)
        {
            if (!IsFree(ring))
            {
                continue;
            }

            _inequalities++;
            Int128 cost = 0;
            foreach (var member in ring.Members)
            {
                cost += node.EntryPrices[member];
            }

            foreach (var trio in node.TrioPrices)
            {
                var inside = ring.Members.Count(m => m == trio.A || m == trio.B || m == trio.C);
                cost += inside >= 2 ? trio.Price : 0;
            }

            var worth = (Int128)ring.Values[goal] * unit * counts;
            for (var g = 0; g < goal; g++)
            {
                worth += (Int128)node.GoalPrices[g] * ring.Values[g];
            }

            for (var i = 0; i < insisted.Length; i++)
            {
                worth += HasGift(ring, insisted[i].From, insisted[i].To) ? node.GiftPrices[i] : 0;
            }

            Require(cost >= worth, $"Exchange {ring.Key} is priced below its worth.");
        }

        Int128 bound = 0;
        foreach (var price in node.EntryPrices)
        {
            bound += price;
        }

        foreach (var trio in node.TrioPrices)
        {
            bound += trio.Price;
        }

        for (var g = 0; g < goal; g++)
        {
            bound -= (Int128)node.GoalPrices[g] * _goals[g].Best;
        }

        foreach (var price in node.GiftPrices)
        {
            bound -= price; // the gift happens exactly once in this branch
        }

        // Values are whole numbers, so a better plan would be better by at least one. The number of three-ways is
        // special: with the transplants already proved to be exactly T = 2a + 3b, b cannot change by one.
        var transplantsSettled = _goals.Take(goal).Any(g => g.Goal == Goal.Transplants);
        var step = _goals[goal].Goal == Goal.FewerThreeWays && transplantsSettled ? 2 : 1;
        var closed = node.ShowsImpossible ? bound < 0 : bound < ((Int128)_goals[goal].Best + step) * unit;
        Require(closed, $"The prices leave room for a better result on {_goals[goal].Goal}.");
    }

    /// <summary>
    /// A gift either happens or it does not. If it does, neither person is in an exchange without it; if it
    /// does not, no exchange contains it. Between them the two branches cover every possible plan.
    /// </summary>
    private bool IsFree(Ring ring)
    {
        foreach (var (from, to, used) in _assumed)
        {
            var hasGift = HasGift(ring, from, to);
            var involved = ring.Members.Contains(from) || ring.Members.Contains(to);
            if (used ? involved && !hasGift : hasGift)
            {
                return false;
            }
        }

        return true;
    }

    private static bool HasGift(Ring ring, int from, int to)
    {
        var at = Array.IndexOf(ring.Members, from);
        return at >= 0 && ring.Members[(at + 1) % ring.Members.Length] == to;
    }

    private void ListRings()
    {
        var n = _graph.Count;
        for (var a = 0; a < n; a++)
        {
            for (var b = a + 1; b < n; b++)
            {
                AddIfPossible([a, b]);
                for (var c = b + 1; c < n; c++)
                {
                    AddIfPossible([a, b, c]);
                    AddIfPossible([a, c, b]);
                }
            }
        }
    }

    private void AddIfPossible(ReadOnlySpan<int> ring)
    {
        var altruists = 0;
        var weight = 0L;
        var reversed = 0;
        for (var i = 0; i < ring.Length; i++)
        {
            var (from, to) = (ring[i], ring[(i + 1) % ring.Length]);
            if (!_graph.HasArc(from, to))
            {
                return;
            }

            weight += _graph.Score(from, to);
            reversed += _graph.HasArc(to, from) ? 1 : 0;
            altruists += _graph.Participants[from].IsAltruist ? 1 : 0;
        }

        if (altruists > 1)
        {
            return;
        }

        var three = ring.Length == 3;
        var values = new long[_goals.Length];
        for (var g = 0; g < values.Length; g++)
        {
            values[g] = _goals[g].Goal switch
            {
                Goal.EffectivePairs => !three || reversed > 0 ? 1 : 0,
                Goal.Transplants => ring.Length,
                Goal.FewerThreeWays => three ? -1 : 0,
                Goal.BackArcs => three ? reversed : 0,
                Goal.Score => weight,
                _ => throw new ProofException("The proof names an unknown goal."),
            };
        }

        int[] members = [.. ring];
        _rings.Add(new Ring(members, KeyOf(members), values));
    }

    /// <summary>The same ring written from any starting point has the same key.</summary>
    private static string KeyOf(int[] ring)
    {
        if (ring.Length is < 2 or > 3)
        {
            throw new ProofException("An exchange must have two or three members.");
        }

        var start = Array.IndexOf(ring, ring.Min());
        return string.Join('>', Enumerable.Range(0, ring.Length).Select(i => ring[(start + i) % ring.Length]));
    }

    private static void Require([System.Diagnostics.CodeAnalysis.DoesNotReturnIf(false)] bool condition, string problem)
    {
        if (!condition)
        {
            throw new ProofException(problem);
        }
    }

#pragma warning disable CA1032, CA1064 // private control flow; it never leaves this class
    private sealed class ProofException(string message) : Exception(message);
#pragma warning restore CA1032, CA1064
}
