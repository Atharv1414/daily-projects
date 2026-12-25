namespace Promotions.Core.Pricing;

/// <summary>
/// Best packing whose cost stays within a budget, by depth-first branch and bound across all components.
/// </summary>
internal sealed class ConstrainedSearch
{
    private readonly IReadOnlyList<ComponentSolver> _solvers;
    private readonly long[] _cost;
    private readonly long _budget;
    private readonly int _nodeLimit;
    private readonly long[] _after;
    private readonly Dictionary<(int, UInt128), List<(long Value, long Cost)>> _seen = [];
    private readonly Stack<int> _path = [];
    private List<int> _best = [];
    private long _bestValue = -1;
    private int _nodes;

    public ConstrainedSearch(IReadOnlyList<ComponentSolver> solvers, long[] cost, long budget, int nodeLimit)
    {
        _solvers = solvers;
        _cost = cost;
        _budget = budget;
        _nodeLimit = nodeLimit;
        _after = new long[solvers.Count + 1];
        for (var i = solvers.Count - 1; i >= 0; i--)
        {
            _after[i] = _after[i + 1] + solvers[i].Best(solvers[i].Full);
        }
    }

    /// <summary>False when a limit stopped the search early, here or inside one of the solvers it leans on.</summary>
    public bool Complete => _nodes <= _nodeLimit && !_solvers.Any(s => s.Exhausted);

    public List<int> Run()
    {
        Visit(0, _solvers.Count > 0 ? _solvers[0].Full : UInt128.Zero, 0, 0);
        return _best;
    }

    private void Visit(int index, UInt128 stock, long value, long cost)
    {
        if (++_nodes > _nodeLimit)
        {
            return;
        }

        if (index == _solvers.Count)
        {
            if (value > _bestValue)
            {
                _bestValue = value;
                _best = [.. _path];
            }

            return;
        }

        var solver = _solvers[index];
        if (value + solver.Best(stock) + _after[index + 1] <= _bestValue || Dominated((index, stock), value, cost))
        {
            return;
        }

        var moves = solver.Moves(stock).ToList();
        if (moves.Count == 0)
        {
            Visit(index + 1, index + 1 < _solvers.Count ? _solvers[index + 1].Full : UInt128.Zero, value, cost);
            return;
        }

        foreach (var (bundle, rest, gain) in moves.OrderByDescending(m => m.Value + solver.Best(m.Remaining)))
        {
            var newCost = cost + (bundle is { } b ? _cost[b] : 0);
            if (newCost > _budget)
            {
                continue;
            }

            if (bundle is { } used)
            {
                _path.Push(used);
            }

            Visit(index, rest, value + gain, newCost);
            if (bundle is not null)
            {
                _path.Pop();
            }
        }
    }

    /// <summary>True when the same stock was already reached with no less value for no more cost.</summary>
    private bool Dominated((int, UInt128) key, long value, long cost)
    {
        if (!_seen.TryGetValue(key, out var front))
        {
            _seen[key] = front = [];
        }

        if (front.Exists(f => f.Value >= value && f.Cost <= cost))
        {
            return true;
        }

        front.RemoveAll(f => f.Value <= value && f.Cost >= cost);
        front.Add((value, cost));
        return false;
    }
}
