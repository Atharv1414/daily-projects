namespace SmartCharging.Domain;

/// <summary>
/// Minimum-cost maximum-flow by successive shortest paths with Johnson potentials.
/// Costs may be negative on the initial graph (used for priority bonuses) as long as there is no negative cycle:
/// the first potentials come from Bellman-Ford, after which every search is Dijkstra on reduced costs.
/// Capacities and costs are integers so results are exact and reproducible.
/// </summary>
public sealed class MinCostFlow
{
    private readonly List<int> _to = [];
    private readonly List<long> _cap = [];
    private readonly List<long> _cost = [];
    private readonly List<int>[] _adjacency;

    public MinCostFlow(int nodeCount)
    {
        ArgumentOutOfRangeException.ThrowIfLessThan(nodeCount, 2);
        NodeCount = nodeCount;
        _adjacency = new List<int>[nodeCount];
        for (var i = 0; i < nodeCount; i++)
        {
            _adjacency[i] = [];
        }
    }

    public int NodeCount { get; }

    public int EdgeCount => _to.Count / 2;

    /// <summary>Number of augmenting paths used by the last <see cref="Solve"/> call (useful in benchmarks).</summary>
    public int Augmentations { get; private set; }

    /// <summary>Adds a directed edge and returns its id, which <see cref="Flow"/> accepts.</summary>
    public int AddEdge(int from, int to, long capacity, long cost)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(capacity);
        var id = _to.Count;
        _to.Add(to);
        _cap.Add(capacity);
        _cost.Add(cost);
        _adjacency[from].Add(id);
        _to.Add(from);
        _cap.Add(0);
        _cost.Add(-cost);
        _adjacency[to].Add(id + 1);
        return id;
    }

    /// <summary>Flow currently on an edge returned by <see cref="AddEdge"/>.</summary>
    public long Flow(int edge) => _cap[edge + 1];

    public (long Flow, long Cost) Solve(int source, int sink)
    {
        var potential = BellmanFord(source);
        var distance = new long[NodeCount];
        var previousEdge = new int[NodeCount];
        long totalFlow = 0;
        long totalCost = 0;
        Augmentations = 0;

        while (true)
        {
            if (!Dijkstra(source, potential, distance, previousEdge))
            {
                break;
            }

            if (distance[sink] == long.MaxValue)
            {
                break;
            }

            for (var v = 0; v < NodeCount; v++)
            {
                if (distance[v] != long.MaxValue)
                {
                    potential[v] += distance[v];
                }
            }

            var push = long.MaxValue;
            for (var v = sink; v != source; v = _to[previousEdge[v] ^ 1])
            {
                push = Math.Min(push, _cap[previousEdge[v]]);
            }

            for (var v = sink; v != source; v = _to[previousEdge[v] ^ 1])
            {
                var e = previousEdge[v];
                _cap[e] -= push;
                _cap[e ^ 1] += push;
                totalCost += push * _cost[e];
            }

            totalFlow += push;
            Augmentations++;
        }

        return (totalFlow, totalCost);
    }

    private long[] BellmanFord(int source)
    {
        var dist = new long[NodeCount];
        Array.Fill(dist, long.MaxValue);
        dist[source] = 0;
        for (var round = 0; round < NodeCount; round++)
        {
            var changed = false;
            for (var u = 0; u < NodeCount; u++)
            {
                if (dist[u] == long.MaxValue)
                {
                    continue;
                }

                foreach (var e in _adjacency[u])
                {
                    if (_cap[e] > 0 && dist[u] + _cost[e] < dist[_to[e]])
                    {
                        dist[_to[e]] = dist[u] + _cost[e];
                        changed = true;
                    }
                }
            }

            if (!changed)
            {
                break;
            }

            if (round == NodeCount - 1)
            {
                throw new InvalidOperationException("The flow network contains a negative-cost cycle.");
            }
        }

        // Unreachable nodes keep potential 0; they can only become reachable through edges whose reverse is saturated.
        for (var v = 0; v < NodeCount; v++)
        {
            if (dist[v] == long.MaxValue)
            {
                dist[v] = 0;
            }
        }

        return dist;
    }

    private bool Dijkstra(int source, long[] potential, long[] distance, int[] previousEdge)
    {
        Array.Fill(distance, long.MaxValue);
        Array.Fill(previousEdge, -1);
        distance[source] = 0;
        var queue = new PriorityQueue<int, long>();
        queue.Enqueue(source, 0);
        var reachedAny = false;
        while (queue.TryDequeue(out var u, out var d))
        {
            if (d != distance[u])
            {
                continue;
            }

            reachedAny = true;
            foreach (var e in _adjacency[u])
            {
                if (_cap[e] <= 0)
                {
                    continue;
                }

                var v = _to[e];
                var reduced = _cost[e] + potential[u] - potential[v];
                var candidate = d + reduced;
                if (candidate < distance[v])
                {
                    distance[v] = candidate;
                    previousEdge[v] = e;
                    queue.Enqueue(v, candidate);
                }
            }
        }

        return reachedAny;
    }
}
