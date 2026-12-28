namespace Quayside.Simulation;

public enum OperationKind
{
    Book,
    Move,
    Cancel,
    View,
}

/// <summary>
/// One request as the client saw it. <see cref="Target"/> is the operation that made the booking.
/// <see cref="Returned"/> stays at the maximum when the client gave up without an answer.
/// </summary>
public sealed record Operation(OperationKind Kind, int Slot, int Target, long Called)
{
    public long Returned { get; set; } = long.MaxValue;

    /// <summary>1 or 0 for a change that was accepted or found the slot full, the lorry count for a view.</summary>
    public int? Answer { get; set; }

    public override string ToString() =>
        $"{Kind} slot {Slot} -> {(Answer is { } a ? a.ToString(System.Globalization.CultureInfo.InvariantCulture) : "no answer")}";
}

/// <summary>
/// Decides whether a history could have come from one server handling one request at a time. If no
/// order of the requests explains every answer, somebody was told something untrue. This is the Wing
/// and Gong search with remembered dead ends.
/// </summary>
public static class HistoryChecker
{
    public const int MaxOperations = 64;

    /// <summary>True if some order explains it. Slots are numbered 0 and 1, each with the given capacity.</summary>
    public static bool IsExplained(IReadOnlyList<Operation> history, int capacity)
    {
        ArgumentNullException.ThrowIfNull(history);
        if (history.Count > MaxOperations)
        {
            throw new ArgumentException($"At most {MaxOperations} operations can be checked.", nameof(history));
        }

        ulong answered = 0;
        for (int i = 0; i < history.Count; i++)
        {
            answered |= history[i].Answer is null ? 0 : 1UL << i;
        }

        var deadEnds = new HashSet<Book>();
        var stack = new Stack<Book>([default]);
        while (stack.TryPop(out Book book))
        {
            if ((book.Done & answered) == answered)
            {
                return true;
            }

            if (!deadEnds.Add(book))
            {
                continue;
            }

            // Anything called after some other request had already returned must come after it.
            long limit = long.MaxValue;
            for (int i = 0; i < history.Count; i++)
            {
                if ((book.Done & (1UL << i)) == 0)
                {
                    limit = Math.Min(limit, history[i].Returned);
                }
            }

            for (int i = 0; i < history.Count; i++)
            {
                if ((book.Done & (1UL << i)) == 0 && history[i].Called < limit
                    && Step(book, i, history[i], capacity) is { } next)
                {
                    stack.Push(next);
                }
            }
        }

        return false;
    }

    /// <summary>The book after this request, or null if its answer does not fit.</summary>
    private static Book? Step(Book book, int index, Operation operation, int capacity)
    {
        ulong here = operation.Slot == 0 ? book.First : book.Second;
        ulong there = operation.Slot == 0 ? book.Second : book.First;
        int answer;
        switch (operation.Kind)
        {
            case OperationKind.Book:
                answer = System.Numerics.BitOperations.PopCount(here) < capacity ? 1 : 0;
                here |= answer == 1 ? 1UL << index : 0;
                break;
            case OperationKind.Move:
                ulong moving = 1UL << operation.Target;
                answer = (there & moving) != 0 && System.Numerics.BitOperations.PopCount(here) < capacity ? 1 : 0;
                if (answer == 1)
                {
                    there &= ~moving;
                    here |= moving;
                }

                break;
            case OperationKind.Cancel:
                ulong leaving = 1UL << operation.Target;
                answer = ((here | there) & leaving) != 0 ? 1 : 0;
                here &= ~leaving;
                there &= ~leaving;
                break;
            default:
                answer = System.Numerics.BitOperations.PopCount(here);
                break;
        }

        if (operation.Answer is { } seen ? seen != answer : answer == 0 || operation.Kind == OperationKind.View)
        {
            return null; // The answer does not fit, or nobody got one and it would have changed nothing.
        }

        ulong done = book.Done | (1UL << index);
        return operation.Slot == 0 ? new Book(done, here, there) : new Book(done, there, here);
    }

    /// <summary>Which requests are placed so far, and which bookings are in each slot as a result.</summary>
    private readonly record struct Book(ulong Done, ulong First, ulong Second);
}
