namespace Mrp.Domain;

/// <summary>
/// The product structure as a directed acyclic graph. Validates it (unknown items, self-references,
/// cycles), assigns low-level codes so every item is planned after all of its parents, and answers
/// explosion and where-used questions.
/// </summary>
public sealed class BomGraph
{
    private readonly Dictionary<string, List<BomLine>> _children;
    private readonly Dictionary<string, List<BomLine>> _parents;
    private readonly Dictionary<string, int> _lowLevelCode;

    public BomGraph(IReadOnlyCollection<string> items, IEnumerable<BomLine> lines)
    {
        ArgumentNullException.ThrowIfNull(items);
        ArgumentNullException.ThrowIfNull(lines);
        var known = items.ToHashSet(StringComparer.Ordinal);
        _children = known.ToDictionary(i => i, _ => new List<BomLine>(), StringComparer.Ordinal);
        _parents = known.ToDictionary(i => i, _ => new List<BomLine>(), StringComparer.Ordinal);

        foreach (var line in lines)
        {
            if (!known.Contains(line.Parent) || !known.Contains(line.Component))
            {
                throw new DomainException($"BOM line {line.Parent} -> {line.Component} refers to an unknown item.");
            }

            if (line.QuantityPer <= 0 || line.ScrapRate is < 0 or >= 1)
            {
                throw new DomainException($"BOM line {line.Parent} -> {line.Component} needs quantity > 0 and scrap in [0, 1).");
            }

            if (line.Parent == line.Component)
            {
                throw new BomCycleException([line.Parent, line.Parent]);
            }

            _children[line.Parent].Add(line);
            _parents[line.Component].Add(line);
        }

        DetectCycles();
        _lowLevelCode = ComputeLowLevelCodes();
        PlanningOrder = [.. _lowLevelCode.OrderBy(kv => kv.Value).ThenBy(kv => kv.Key, StringComparer.Ordinal).Select(kv => kv.Key)];
    }

    /// <summary>Items sorted by low-level code: every parent comes before every one of its components.</summary>
    public IReadOnlyList<string> PlanningOrder { get; }

    public int MaxLevel => _lowLevelCode.Count == 0 ? 0 : _lowLevelCode.Values.Max();

    public int LowLevelCode(string item) => _lowLevelCode.TryGetValue(item, out var c) ? c : throw new UnknownItemException(item);

    public IReadOnlyList<BomLine> ChildrenOf(string item) => _children.TryGetValue(item, out var c) ? c : [];

    public IReadOnlyList<BomLine> ParentsOf(string item) => _parents.TryGetValue(item, out var p) ? p : [];

    /// <summary>The item and everything beneath it, at any depth.</summary>
    public IReadOnlySet<string> Descendants(string item)
    {
        var seen = new HashSet<string>(StringComparer.Ordinal) { item };
        var stack = new Stack<string>();
        stack.Push(item);
        while (stack.Count > 0)
        {
            foreach (var line in ChildrenOf(stack.Pop()))
            {
                if (seen.Add(line.Component))
                {
                    stack.Push(line.Component);
                }
            }
        }

        return seen;
    }

    /// <summary>Indented explosion: one row per path, with the quantity needed for <paramref name="quantity"/> of the top item.</summary>
    public IReadOnlyList<ExplosionRow> Explode(string item, decimal quantity, DateOnly onDate)
    {
        var rows = new List<ExplosionRow>();
        Walk(item, quantity, 1);
        return rows;

        void Walk(string parent, decimal parentQty, int level)
        {
            foreach (var line in ChildrenOf(parent).Where(l => l.IsEffectiveOn(onDate)).OrderBy(l => l.Component, StringComparer.Ordinal))
            {
                var qty = line.Extend(parentQty);
                rows.Add(new ExplosionRow(level, parent, line.Component, line.QuantityPer, qty));
                Walk(line.Component, qty, level + 1);
            }
        }
    }

    /// <summary>Every top-level item (no parents) that uses <paramref name="item"/> somewhere beneath it.</summary>
    public IReadOnlySet<string> EndItemsUsing(string item)
    {
        var result = new SortedSet<string>(StringComparer.Ordinal);
        var seen = new HashSet<string>(StringComparer.Ordinal);
        var stack = new Stack<string>();
        stack.Push(item);
        while (stack.Count > 0)
        {
            var current = stack.Pop();
            if (!seen.Add(current))
            {
                continue;
            }

            var parents = ParentsOf(current);
            if (parents.Count == 0 && current != item)
            {
                result.Add(current);
            }

            foreach (var p in parents)
            {
                stack.Push(p.Parent);
            }
        }

        return result;
    }

    /// <summary>Iterative three-colour DFS so a deep BOM cannot overflow the stack; reports the loop it finds.</summary>
    private void DetectCycles()
    {
        var colour = _children.Keys.ToDictionary(k => k, _ => 0, StringComparer.Ordinal);
        foreach (var root in _children.Keys.Order(StringComparer.Ordinal))
        {
            if (colour[root] != 0)
            {
                continue;
            }

            var path = new List<string>();
            var stack = new Stack<(string Node, int Next)>();
            stack.Push((root, 0));
            colour[root] = 1;
            path.Add(root);
            while (stack.Count > 0)
            {
                var (node, next) = stack.Pop();
                var children = _children[node];
                if (next < children.Count)
                {
                    stack.Push((node, next + 1));
                    var child = children[next].Component;
                    if (colour[child] == 1)
                    {
                        var start = path.IndexOf(child);
                        throw new BomCycleException([.. path.Skip(start), child]);
                    }

                    if (colour[child] == 0)
                    {
                        colour[child] = 1;
                        path.Add(child);
                        stack.Push((child, 0));
                    }
                }
                else
                {
                    colour[node] = 2;
                    path.RemoveAt(path.Count - 1);
                }
            }
        }
    }

    /// <summary>Low-level code = length of the longest path from any end item, found by Kahn's topological order.</summary>
    private Dictionary<string, int> ComputeLowLevelCodes()
    {
        var indegree = _children.Keys.ToDictionary(k => k, k => _parents[k].Select(l => l.Parent).Distinct().Count(), StringComparer.Ordinal);
        var level = _children.Keys.ToDictionary(k => k, _ => 0, StringComparer.Ordinal);
        var queue = new Queue<string>(indegree.Where(kv => kv.Value == 0).Select(kv => kv.Key).Order(StringComparer.Ordinal));
        while (queue.Count > 0)
        {
            var node = queue.Dequeue();
            foreach (var child in _children[node].Select(l => l.Component).Distinct())
            {
                level[child] = Math.Max(level[child], level[node] + 1);
                if (--indegree[child] == 0)
                {
                    queue.Enqueue(child);
                }
            }
        }

        return level;
    }
}

/// <summary>One line of an indented bill.</summary>
public sealed record ExplosionRow(int Level, string Parent, string Component, decimal QuantityPer, decimal ExtendedQuantity);
