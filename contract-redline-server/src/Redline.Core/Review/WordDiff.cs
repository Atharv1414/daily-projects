namespace Redline.Core.Review;

public enum DiffKind
{
    Same,
    Added,
    Removed,
}

public sealed record DiffPart(DiffKind Kind, string Text);

/// <summary>
/// Word-level comparison of two texts with Myers' O(ND) algorithm. Used to compare issued versions,
/// where the question is "what reads differently", not "who typed what".
/// </summary>
public static class WordDiff
{
    /// <summary>Beyond this many edits the middle is shown as one replacement; nobody reads it word by word.</summary>
    public const int MaxEdits = 2_000;

    public static IReadOnlyList<DiffPart> Compare(string before, string after)
    {
        var a = Tokenise(before);
        var b = Tokenise(after);
        var head = 0;
        while (head < a.Count && head < b.Count && a[head] == b[head])
        {
            head++;
        }

        var tail = 0;
        while (tail < a.Count - head && tail < b.Count - head && a[^(tail + 1)] == b[^(tail + 1)])
        {
            tail++;
        }

        var parts = new PartBuilder();
        a.Take(head).ToList().ForEach(t => parts.Add(DiffKind.Same, t));
        Middle(a.GetRange(head, a.Count - head - tail), b.GetRange(head, b.Count - head - tail), parts);
        a.TakeLast(tail).ToList().ForEach(t => parts.Add(DiffKind.Same, t));
        return parts.Build();
    }

    /// <summary>Words, runs of white space and single punctuation marks. Joining them gives the text back.</summary>
    internal static List<string> Tokenise(string text)
    {
        ArgumentNullException.ThrowIfNull(text);
        var tokens = new List<string>();
        for (var i = 0; i < text.Length;)
        {
            var start = i;
            if (IsWord(text[i]))
            {
                while (i < text.Length && IsWord(text[i]))
                {
                    i++;
                }
            }
            else if (text[i] == ' ')
            {
                while (i < text.Length && text[i] == ' ')
                {
                    i++;
                }
            }
            else
            {
                i += char.IsHighSurrogate(text[i]) && i + 1 < text.Length ? 2 : 1;
            }

            tokens.Add(text[start..i]);
        }

        return tokens;
    }

    private static bool IsWord(char c) => char.IsLetterOrDigit(c) || c is '\'' or '’' or '£' or '%';

    private static void Middle(List<string> a, List<string> b, PartBuilder parts)
    {
        var trace = Search(a, b);
        if (trace is null)
        {
            a.ForEach(t => parts.Add(DiffKind.Removed, t));
            b.ForEach(t => parts.Add(DiffKind.Added, t));
            return;
        }

        // Walk back from the end, then emit forwards.
        var steps = new Stack<(DiffKind Kind, string Text)>();
        var (x, y) = (a.Count, b.Count);
        for (var d = trace.Count - 1; d >= 0; d--)
        {
            var reach = trace[d];
            var k = x - y;
            var down = k == -d || (k != d && Get(reach, d, k - 1) < Get(reach, d, k + 1));
            var previousK = down ? k + 1 : k - 1;
            var previousX = d == 0 ? 0 : Get(reach, d, previousK);
            var previousY = d == 0 ? 0 : previousX - previousK;
            while (x > previousX && y > previousY)
            {
                steps.Push((DiffKind.Same, a[--x]));
                y--;
            }

            if (d > 0)
            {
                steps.Push(down ? (DiffKind.Added, b[--y]) : (DiffKind.Removed, a[--x]));
            }
        }

        foreach (var (kind, text) in steps)
        {
            parts.Add(kind, text);
        }
    }

    /// <summary>Furthest-reaching points before each round d, for diagonals -d-1..d+1.</summary>
    private static List<int[]>? Search(List<string> a, List<string> b)
    {
        var trace = new List<int[]>();
        var limit = Math.Min(a.Count + b.Count, MaxEdits);
        var reach = new int[(2 * limit) + 3];
        var centre = limit + 1;
        for (var d = 0; d <= limit; d++)
        {
            trace.Add(reach[(centre - d - 1)..(centre + d + 2)]);
            for (var k = -d; k <= d; k += 2)
            {
                var x = k == -d || (k != d && reach[centre + k - 1] < reach[centre + k + 1])
                    ? reach[centre + k + 1]
                    : reach[centre + k - 1] + 1;
                var y = x - k;
                while (x < a.Count && y < b.Count && a[x] == b[y])
                {
                    x++;
                    y++;
                }

                reach[centre + k] = x;
                if (x >= a.Count && y >= b.Count)
                {
                    return trace;
                }
            }
        }

        return null;
    }

    private static int Get(int[] reach, int d, int k) => reach[k + d + 1];

    /// <summary>Joins neighbours and puts removals before additions, the order a reader expects.</summary>
    private sealed class PartBuilder
    {
        private readonly List<DiffPart> _parts = [];
        private readonly System.Text.StringBuilder _same = new();
        private readonly System.Text.StringBuilder _removed = new();
        private readonly System.Text.StringBuilder _added = new();

        public void Add(DiffKind kind, string text)
        {
            if (kind == DiffKind.Same)
            {
                FlushEdits();
                _same.Append(text);
                return;
            }

            Flush(_same, DiffKind.Same);
            (kind == DiffKind.Added ? _added : _removed).Append(text);
        }

        public List<DiffPart> Build()
        {
            Flush(_same, DiffKind.Same);
            FlushEdits();
            return _parts;
        }

        private void FlushEdits()
        {
            Flush(_removed, DiffKind.Removed);
            Flush(_added, DiffKind.Added);
        }

        private void Flush(System.Text.StringBuilder text, DiffKind kind)
        {
            if (text.Length > 0)
            {
                _parts.Add(new DiffPart(kind, text.ToString()));
                text.Clear();
            }
        }
    }
}
