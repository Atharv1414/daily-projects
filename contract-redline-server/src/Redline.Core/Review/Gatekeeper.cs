using Redline.Core.Crdt;

namespace Redline.Core.Review;

public enum Role
{
    /// <summary>Can read the redline.</summary>
    Viewer,

    /// <summary>Can propose changes.</summary>
    Drafter,

    /// <summary>Can also accept or reject the other side's changes.</summary>
    Approver,
}

public sealed record Author(int Replica, string Party, Role Role);

public enum RefusalReason
{
    NotAllowed,
    Malformed,
    Gap,
    Conflict,
}

public sealed record Refusal(RefusalReason Reason, string Message);

/// <summary>
/// The rules an operation must pass before the server stores it. A CRDT merges anything it is given,
/// so who may propose and who may agree has to be checked here, against the document as it stands.
/// </summary>
public static class Gatekeeper
{
    public const int MaxInsertLength = 200_000;
    public const int MaxDeleteRanges = 10_000;

    public static Refusal? Check(ContractDocument document, Op op, Author author)
    {
        ArgumentNullException.ThrowIfNull(document);
        ArgumentNullException.ThrowIfNull(op);
        ArgumentNullException.ThrowIfNull(author);

        if (author.Role < Role.Drafter)
        {
            return Deny("Viewers cannot change the contract.");
        }

        if (op.Id.Replica != author.Replica || op.Party != author.Party)
        {
            return Deny("The operation is signed as someone else.");
        }

        if (op.Id.Counter < 1 || op.Span < 1)
        {
            return Malformed("Counters start at 1 and an insert needs text.");
        }

        if (op.Id.Counter != document.Version[author.Replica] + 1)
        {
            return new Refusal(RefusalReason.Gap, $"Expected counter {document.Version[author.Replica] + 1}, got {op.Id.Counter}.");
        }

        return op switch
        {
            InsertOp insert => CheckInsert(document, insert),
            DeleteOp delete => CheckDelete(document, delete),
            DecideOp decide => CheckDecision(document, decide, author),
            _ => Malformed("Unknown operation."),
        };
    }

    private static Refusal? CheckInsert(ContractDocument document, InsertOp op)
    {
        if (op.ChangeId is not { } changeId)
        {
            return Deny("Every edit after the original draft has to be a tracked change.");
        }

        if (op.Text.Length > MaxInsertLength || !TextRules.IsWellFormed(op.Text) || op.Text.Any(IsForbidden))
        {
            return Malformed("The text is too long or contains control characters.");
        }

        if (op.Parent is { } parent)
        {
            if (!document.HasCharacter(parent))
            {
                return Missing(document, parent);
            }

            var neighbour = document.CharacterAt(parent);
            if (op.Side == Side.Right ? char.IsHighSurrogate(neighbour) : char.IsLowSurrogate(neighbour))
            {
                return Malformed("The text would land inside a character.");
            }
        }
        else if (op.Side == Side.Left)
        {
            return Malformed("Nothing can be placed before the start of the document.");
        }

        return CheckChange(document, changeId, op);
    }

    private static Refusal? CheckDelete(ContractDocument document, DeleteOp op)
    {
        if (op.Targets is null or { Count: 0 } || op.Targets.Count > MaxDeleteRanges)
        {
            return Malformed($"A deletion needs between 1 and {MaxDeleteRanges} ranges.");
        }

        foreach (var range in op.Targets)
        {
            if (range.From < 1 || range.To < range.From)
            {
                return Malformed("A range has to run forwards.");
            }

            if (!document.Version.Contains(new OpId(range.Replica, range.To)))
            {
                return Missing(document, new OpId(range.Replica, range.To));
            }

            if (!document.IsAllText(range))
            {
                return Malformed($"{range.Replica}:{range.From}-{range.To} is not all text.");
            }

            if (char.IsLowSurrogate(document.CharacterAt(new OpId(range.Replica, range.From)))
                || char.IsHighSurrogate(document.CharacterAt(new OpId(range.Replica, range.To))))
            {
                return Malformed("A range would cut a character in half.");
            }
        }

        return CheckChange(document, op.ChangeId, op);
    }

    private static Refusal? CheckChange(ContractDocument document, OpId changeId, Op op)
    {
        if (changeId == op.Id)
        {
            return null;
        }

        return changeId.Replica == op.Id.Replica && document.PartyOf(changeId) is not null
            ? null
            : Deny("An edit can only join a change made in the same session.");
    }

    private static Refusal? CheckDecision(ContractDocument document, DecideOp op, Author author)
    {
        if (author.Role < Role.Approver)
        {
            return Deny("Only an approver can accept or reject changes.");
        }

        if (op.Supersedes is null || document.FindChange(op.ChangeId) is not { } change)
        {
            return Malformed($"There is no change {op.ChangeId}.");
        }

        if (change.Party == author.Party)
        {
            return Deny("A side cannot accept or reject its own change.");
        }

        if (op.Through < op.ChangeId.Counter || op.Through > change.LastCounter)
        {
            return Malformed("The decision does not match any part of the change.");
        }

        var earlier = document.DecisionsOn(op.ChangeId);
        if (op.Supersedes.Except(earlier).Any())
        {
            return Malformed("The decision supersedes something that is not a decision on this change.");
        }

        // Concurrent decisions are let through and shown as a dispute. Knowingly undoing an
        // acceptance is not: agreed text only changes through a new tracked change.
        if (op.Verdict == Verdict.Reject
            && document.StatusAt(op.ChangeId, op.Through) == ChangeStatus.Accepted
            && op.Supersedes.Count == earlier.Count)
        {
            return new Refusal(RefusalReason.Conflict, "The change is already agreed. Propose a new change instead.");
        }

        return null;
    }

    private static bool IsForbidden(char c) => char.IsControl(c) && c is not ('\n' or '\t');

    private static Refusal Deny(string message) => new(RefusalReason.NotAllowed, message);

    private static Refusal Malformed(string message) => new(RefusalReason.Malformed, message);

    private static Refusal Missing(ContractDocument document, OpId id) =>
        document.Version.Contains(id)
            ? Malformed($"{id} is not a character.")
            : new Refusal(RefusalReason.Gap, $"{id} has not reached the server.");
}
