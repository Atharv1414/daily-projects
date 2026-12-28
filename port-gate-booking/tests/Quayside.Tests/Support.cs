using Quayside.Raft;

namespace Quayside.Tests;

/// <summary>A disk in memory whose files the test can read and damage.</summary>
internal sealed class MemoryDisk : IDisk
{
    public Dictionary<string, byte[]> Files { get; } = [];

    public byte[]? Read(string name) => Files.GetValueOrDefault(name);

    public void Append(string name, ReadOnlySpan<byte> bytes) => Files[name] = [.. Files.GetValueOrDefault(name) ?? [], .. bytes];

    public void Flush(string name)
    {
    }

    public void Replace(string name, ReadOnlySpan<byte> bytes) => Files[name] = bytes.ToArray();
}

/// <summary>Raft nodes joined by a list of messages that the test delivers when it wants to.</summary>
internal sealed class Net
{
    private readonly Queue<Envelope> _wire = new();

    public Net(int servers, RaftOptions? options = null, Func<int, SavedState>? saved = null)
    {
        int[] members = [.. Enumerable.Range(1, servers)];
        foreach (int id in members)
        {
            Nodes[id] = new RaftNode(id, members, options ?? new RaftOptions(), saved?.Invoke(id) ?? SavedState.Empty, new Random(id));
        }
    }

    public Dictionary<int, RaftNode> Nodes { get; } = [];

    public Dictionary<int, List<LogEntry>> Applied { get; } = [];

    public List<ReadOutcome> Reads { get; } = [];

    public HashSet<int> CutOff { get; } = [];

    public RaftNode this[int id] => Nodes[id];

    public static SavedState Log(long term, params long[] terms) =>
        new(new HardState(term, null), null, [.. terms.Select((t, i) => new LogEntry(i + 1, t, [(byte)t]))]);

    public void Collect()
    {
        foreach (RaftNode node in Nodes.Values)
        {
            Ready ready = node.TakeReady();
            Applied.TryAdd(node.Id, []);
            Applied[node.Id].AddRange(ready.Committed);
            Reads.AddRange(ready.Reads);
            foreach (Envelope envelope in ready.Messages)
            {
                _wire.Enqueue(envelope);
            }
        }
    }

    public void Run()
    {
        Collect();
        while (_wire.TryDequeue(out Envelope e))
        {
            if (!CutOff.Contains(e.From) && !CutOff.Contains(e.To))
            {
                Nodes[e.To].Receive(e.From, e.Message);
            }

            Collect();
        }
    }

    public void Tick(int id, int times)
    {
        for (int i = 0; i < times; i++)
        {
            Nodes[id].Tick();
            Run();
        }
    }

    /// <summary>Only this server's clock runs until it stands for election.</summary>
    public void Elect(int id)
    {
        for (int i = 0; i < 60 && Nodes[id].Role != Role.Leader; i++)
        {
            Tick(id, 1);
        }

        Assert.Equal(Role.Leader, Nodes[id].Role);
    }
}
