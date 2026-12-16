namespace Redline.Core.Crdt;

/// <summary>
/// A treap holding the runs in document order, with the visible length of every subtree. It turns
/// "character 18,204" into a run, and a run into a position, in O(log n).
/// </summary>
internal sealed class OrderIndex
{
    private Run _root;
    private uint _random = 2463534242;

    public OrderIndex(Run first)
    {
        first.Priority = NextPriority();
        first.VisibleSum = first.VisibleLength;
        _root = first;
        Count = 1;
    }

    public int Count { get; private set; }

    public int VisibleLength => _root.VisibleSum;

    public void InsertAfter(Run anchor, Run run)
    {
        if (anchor.TreeRight is null)
        {
            anchor.TreeRight = run;
            Attach(run, anchor);
        }
        else
        {
            var node = anchor.TreeRight;
            while (node.TreeLeft is not null)
            {
                node = node.TreeLeft;
            }

            node.TreeLeft = run;
            Attach(run, node);
        }
    }

    public void InsertBefore(Run anchor, Run run) =>
        InsertAfter(Previous(anchor) ?? throw new InvalidOperationException("Nothing sorts before the root."), run);

    /// <summary>Call after a run's length or state changed.</summary>
    public static void Refresh(Run run)
    {
        for (var node = run; node is not null; node = node.TreeParent)
        {
            Recount(node);
        }
    }

    /// <summary>Finds the run and offset of the visible character at <paramref name="position"/>.</summary>
    public (Run Run, int Offset) Find(int position)
    {
        ArgumentOutOfRangeException.ThrowIfNegative(position);
        ArgumentOutOfRangeException.ThrowIfGreaterThanOrEqual(position, VisibleLength);
        var node = _root;
        while (true)
        {
            var left = node.TreeLeft?.VisibleSum ?? 0;
            if (position < left)
            {
                node = node.TreeLeft!;
                continue;
            }

            position -= left;
            if (position < node.VisibleLength)
            {
                return (node, position);
            }

            position -= node.VisibleLength;
            node = node.TreeRight!;
        }
    }

    /// <summary>Number of visible characters before the run.</summary>
    public static int PositionOf(Run run)
    {
        var position = run.TreeLeft?.VisibleSum ?? 0;
        for (var node = run; node.TreeParent is { } parent; node = parent)
        {
            if (parent.TreeRight == node)
            {
                position += parent.VisibleLength + (parent.TreeLeft?.VisibleSum ?? 0);
            }
        }

        return position;
    }

    public static Run? Next(Run run)
    {
        if (run.TreeRight is { } node)
        {
            while (node.TreeLeft is not null)
            {
                node = node.TreeLeft;
            }

            return node;
        }

        var child = run;
        while (child.TreeParent is { } parent)
        {
            if (parent.TreeLeft == child)
            {
                return parent;
            }

            child = parent;
        }

        return null;
    }

    public static Run? Previous(Run run)
    {
        if (run.TreeLeft is { } node)
        {
            while (node.TreeRight is not null)
            {
                node = node.TreeRight;
            }

            return node;
        }

        var child = run;
        while (child.TreeParent is { } parent)
        {
            if (parent.TreeRight == child)
            {
                return parent;
            }

            child = parent;
        }

        return null;
    }

    private static void Recount(Run node) =>
        node.VisibleSum = node.VisibleLength + (node.TreeLeft?.VisibleSum ?? 0) + (node.TreeRight?.VisibleSum ?? 0);

    private void Attach(Run run, Run parent)
    {
        run.TreeParent = parent;
        run.Priority = NextPriority();
        Count++;
        Refresh(run);
        while (run.TreeParent is { } above && above.Priority < run.Priority)
        {
            RotateUp(run, above);
        }
    }

    private void RotateUp(Run run, Run parent)
    {
        var grandparent = parent.TreeParent;
        if (parent.TreeLeft == run)
        {
            parent.TreeLeft = run.TreeRight;
            if (run.TreeRight is not null)
            {
                run.TreeRight.TreeParent = parent;
            }

            run.TreeRight = parent;
        }
        else
        {
            parent.TreeRight = run.TreeLeft;
            if (run.TreeLeft is not null)
            {
                run.TreeLeft.TreeParent = parent;
            }

            run.TreeLeft = parent;
        }

        parent.TreeParent = run;
        run.TreeParent = grandparent;
        if (grandparent is null)
        {
            _root = run;
        }
        else if (grandparent.TreeLeft == parent)
        {
            grandparent.TreeLeft = run;
        }
        else
        {
            grandparent.TreeRight = run;
        }

        Recount(parent);
        Recount(run);
    }

    // xorshift32: the shape of the treap never affects results, so it only has to be cheap.
    private uint NextPriority()
    {
        _random ^= _random << 13;
        _random ^= _random >> 17;
        _random ^= _random << 5;
        return _random;
    }
}
