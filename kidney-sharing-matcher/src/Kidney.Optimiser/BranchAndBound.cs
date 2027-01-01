using Kidney.Domain;

namespace Kidney.Optimiser;

internal sealed record SearchResult(int[] Chosen, long Value, ProofNode Proof, int Nodes, int Pivots);

/// <summary>
/// Finds the best whole-number answer. Each node solves the relaxed problem; if that gives a fraction of an
/// exchange, the search splits on one gift in it. Every node that is closed leaves prices behind, and those are the proof.
/// </summary>
internal sealed class BranchAndBound
{
    private const double Whole = 1e-6;
    private const int Rounds = 12;
    private const long Unit = PriceNode.Denominator;

    private readonly PackingProblem _problem;
    private readonly Decisions _decisions;
    private readonly int _step;
    private readonly int _nodeLimit;
    private readonly CancellationToken _cancel;
    private int[] _best;
    private long _bestValue;
    private int _nodes;
    private int _pivots;

    private BranchAndBound(PackingProblem problem, int[] start, int step, int nodeLimit, CancellationToken cancel)
    {
        _problem = problem;
        _step = step;
        _decisions = new Decisions(problem.Exchanges);
        _nodeLimit = nodeLimit;
        _cancel = cancel;
        _best = start;
        _bestValue = start.Sum(c => problem.Values[c]);
    }

    /// <param name="start">A selection that already keeps every floor: the best for the goal before.</param>
    /// <param name="step">The smallest amount by which a better answer could be better.</param>
    public static SearchResult Solve(PackingProblem problem, int[] start, int step, int nodeLimit, CancellationToken cancel)
    {
        var search = new BranchAndBound(problem, start, step, nodeLimit, cancel);
        var proof = search.Explore(problem, []);
        return new SearchResult(search._best, search._bestValue, proof, search._nodes, search._pivots);
    }

    private ProofNode Explore(PackingProblem problem, List<Trio> trios)
    {
        _cancel.ThrowIfCancellationRequested();
        if (++_nodes > _nodeLimit)
        {
            throw new SolverException($"No proof after {_nodeLimit} branches.");
        }

        var relaxation = Relax(problem, ref trios);
        if (!relaxation.Feasible)
        {
            var (node, impossible) = ExactPricing.Round(problem.WithNoValue(), _decisions, trios, relaxation, _problem.Floors.Length);
            return impossible < 0
                ? node
                : throw new SolverException("A branch looked impossible but could not be proved so.");
        }

        var split = MostUndecided(relaxation.Shares);
        if (split is null)
        {
            Consider(relaxation.Shares);
        }

        var (prices, bound) = ExactPricing.Round(problem, _decisions, trios, relaxation, _problem.Floors.Length);

        // Values move in whole steps, so "less than one step better" means "no better".
        if (bound < ((Int128)_bestValue + _step) * Unit)
        {
            return prices;
        }

        if (split is not var (from, to))
        {
            throw new SolverException("A whole-number answer was found but could not be proved best.");
        }

        return Split(problem, from, to, trios);
    }

    /// <summary>Solves the relaxed problem, adding rules that the answer breaks until it breaks none.</summary>
    private Relaxation Relax(PackingProblem problem, ref List<Trio> trios)
    {
        for (var round = 0; ; round++)
        {
            var relaxation = SimplexSolver.Solve(problem, _decisions, trios, _nodes + round);
            _pivots += relaxation.Pivots;
            if (!relaxation.Feasible || round == Rounds || relaxation.Value < _bestValue + _step - 0.3)
            {
                return relaxation;
            }

            var broken = TrioRules.Broken(problem, relaxation.Shares);
            if (broken.Count == 0)
            {
                return relaxation;
            }

            trios = [.. trios, .. broken];
        }
    }

    private SplitNode Split(PackingProblem problem, int from, int to, List<Trio> trios)
    {
        // The gift has to be insisted on. Only barring what conflicts with it is not enough: an earlier goal can
        // hold half an exchange in place, and then neither branch would change anything.
        long[] hasGift = [.. problem.Exchanges.Select(e => e.HasGift(from, to) ? 1L : 0L)];
        var insisting = problem with { Floors = problem.Floors.Add(new Floor(hasGift, 1)) };
        _decisions.Reserve(from, to);
        var with = Explore(insisting, trios);
        _decisions.Reserve(from, to, undo: true);

        _decisions.Forbid(from, to);
        var without = Explore(problem, trios);
        _decisions.Forbid(from, to, undo: true);
        return new SplitNode(from, to, without, with);
    }

    /// <summary>
    /// The gift whose total use is closest to a half. If every gift is used wholly or not at all, each donor
    /// has one recipient, so the exchanges are whole as well.
    /// </summary>
    private (int From, int To)? MostUndecided(double[] shares)
    {
        var use = new Dictionary<(int From, int To), double>();
        for (var c = 0; c < shares.Length; c++)
        {
            if (shares[c] is <= Whole or >= 1 - Whole)
            {
                continue;
            }

            var members = _problem.Exchanges[c].Members;
            for (var i = 0; i < members.Length; i++)
            {
                var gift = (members[i], members[(i + 1) % members.Length]);
                use[gift] = use.GetValueOrDefault(gift) + shares[c];
            }
        }

        (int, int)? best = null;
        var bestDistance = 0.5 - Whole;
        foreach (var (gift, total) in use)
        {
            var distance = Math.Abs(total - 0.5);
            if (distance < bestDistance - Whole || (distance < bestDistance + Whole && best is { } b && gift.CompareTo(b) < 0))
            {
                best = gift;
                bestDistance = distance;
            }
        }

        return best;
    }

    /// <summary>Re-checks a whole-number answer in integers, then keeps it if it is better.</summary>
    private void Consider(double[] shares)
    {
        int[] chosen = [.. Enumerable.Range(0, shares.Length).Where(c => shares[c] > 0.5)];
        var used = new bool[_problem.Entries];
        foreach (var member in chosen.SelectMany(c => _problem.Exchanges[c].Members))
        {
            if (used[member])
            {
                throw new SolverException("The relaxed answer used an entry twice.");
            }

            used[member] = true;
        }

        if (_problem.Floors.Any(f => chosen.Sum(c => f.Values[c]) < f.AtLeast))
        {
            throw new SolverException("The relaxed answer gave up an earlier goal.");
        }

        var value = chosen.Sum(c => _problem.Values[c]);
        if (value > _bestValue)
        {
            _best = chosen;
            _bestValue = value;
        }
    }
}
