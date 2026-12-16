using System.Security.Cryptography;
using Redline.Core.Crdt;

namespace Redline.Sim;

/// <summary>
/// The same CRDT written the obvious way: one tree node per character, no runs, no index, and state
/// worked out from scratch on every read. Slow, but short enough to check by eye, so the tests use
/// it to judge the fast version and the benchmark uses it as the baseline.
/// </summary>
public sealed class ReferenceDocument
{
    private sealed class Node(OpId id, char text, OpId? change, string party)
    {
        public OpId Id { get; } = id;

        public char Text { get; } = text;

        public OpId? Change { get; } = change;

        public string Party { get; } = party;

        public List<Node> Lefts { get; } = [];

        public List<Node> Rights { get; } = [];

        public List<DeleteOp> Strikes { get; } = [];
    }

    private readonly Node _root = new(new OpId(-1, 0), '\0', null, string.Empty);
    private readonly Dictionary<OpId, Node> _nodes = [];
    private readonly Dictionary<OpId, List<DecideOp>> _decisions = [];

    /// <summary>Operations have to arrive after the ones they depend on; there is no buffering here.</summary>
    public void Apply(Op op)
    {
        switch (op)
        {
            case InsertOp insert:
                var parent = insert.Parent is { } p ? _nodes[p] : _root;
                var siblings = insert.Side == Side.Left ? parent.Lefts : parent.Rights;
                for (var i = 0; i < insert.Text.Length; i++)
                {
                    var id = new OpId(op.Id.Replica, op.Id.Counter + i);
                    var node = new Node(id, insert.Text[i], insert.ChangeId, op.Party);
                    _nodes.Add(id, node);
                    siblings.Add(node);
                    siblings.Sort((a, b) => a.Id.CompareTo(b.Id));
                    siblings = node.Rights;
                }

                break;
            case DeleteOp delete:
                foreach (var range in delete.Targets)
                {
                    for (var c = range.From; c <= range.To; c++)
                    {
                        _nodes[new OpId(range.Replica, c)].Strikes.Add(delete);
                    }
                }

                break;
            case DecideOp decide:
                if (!_decisions.TryGetValue(decide.ChangeId, out var list))
                {
                    _decisions[decide.ChangeId] = list = [];
                }

                list.Add(decide);
                break;
            default:
                throw new ArgumentException("Unknown operation.", nameof(op));
        }
    }

    public string ScreenText() =>
        string.Concat(InOrder().Where(n => StateOf(n) != TextState.Gone).Select(n => n.Text));

    /// <summary>Same bytes as <see cref="ContractDocument.Fingerprint"/>.</summary>
    public string Fingerprint()
    {
        using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        foreach (var node in InOrder())
        {
            hash.AppendData(BitConverter.GetBytes(node.Id.Replica));
            hash.AppendData(BitConverter.GetBytes(node.Id.Counter));
            hash.AppendData(BitConverter.GetBytes((int)node.Text));
            hash.AppendData([(byte)StateOf(node)]);
        }

        return Convert.ToHexStringLower(hash.GetHashAndReset());
    }

    private IEnumerable<Node> InOrder()
    {
        // Explicit stack: typed text is a chain as deep as the document is long.
        var stack = new Stack<(Node Node, bool Emit)>([(_root, false)]);
        while (stack.TryPop(out var top))
        {
            if (top.Emit)
            {
                if (top.Node != _root)
                {
                    yield return top.Node;
                }

                continue;
            }

            for (var i = top.Node.Rights.Count - 1; i >= 0; i--)
            {
                stack.Push((top.Node.Rights[i], false));
            }

            stack.Push((top.Node, true));
            for (var i = top.Node.Lefts.Count - 1; i >= 0; i--)
            {
                stack.Push((top.Node.Lefts[i], false));
            }
        }
    }

    private Verdict? Settled(OpId change, long counter)
    {
        var covering = _decisions.GetValueOrDefault(change, []).Where(d => d.Through >= counter).ToList();
        var replaced = covering.SelectMany(d => d.Supersedes).ToHashSet();
        var verdicts = covering.Where(d => !replaced.Contains(d.Id)).Select(d => d.Verdict).Distinct().ToList();
        return verdicts.Count == 1 ? verdicts[0] : null;
    }

    private TextState StateOf(Node node)
    {
        var insertion = node.Change is { } change ? Settled(change, node.Id.Counter) : Verdict.Accept;
        var open = node.Strikes.Where(s => Settled(s.ChangeId, s.Id.Counter) is null).ToList();
        if (insertion == Verdict.Reject
            || node.Strikes.Any(s => Settled(s.ChangeId, s.Id.Counter) == Verdict.Accept)
            || (insertion is null && open.Any(s => s.Party == node.Party)))
        {
            return TextState.Gone;
        }

        return insertion is null
            ? open.Count > 0 ? TextState.Contested : TextState.Proposed
            : open.Count > 0 ? TextState.Struck : TextState.Agreed;
    }
}
