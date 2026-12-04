namespace Screening.Domain;

public enum CaseStatus
{
    Open,
    Assigned,
    AwaitingApproval,
    Released,
    ConfirmedFraud,
}

public enum CaseAction
{
    Release,
    ConfirmFraud,
}

public enum CasePriority
{
    Normal,
    High,
}

/// <summary>Raised when an action breaks the four-eyes control or the case is in the wrong state.</summary>
public sealed class CaseRuleException(string message) : InvalidOperationException(message);

/// <summary>
/// Held-payment case with a maker-checker control: an analyst investigates and proposes an outcome, and a different,
/// senior person approves it. Nobody can both propose and approve, so one compromised or careless account cannot
/// release a held payment alone.
/// </summary>
public sealed class ReviewCase
{
    public static readonly TimeSpan HighPrioritySla = TimeSpan.FromHours(1);
    public static readonly TimeSpan NormalSla = TimeSpan.FromHours(4);

    public required Guid PaymentId { get; init; }

    public required CasePriority Priority { get; init; }

    public required DateTimeOffset OpenedAt { get; init; }

    public CaseStatus Status { get; private set; } = CaseStatus.Open;

    public string? AssignedTo { get; private set; }

    public CaseAction? ProposedAction { get; private set; }

    public string? ProposedBy { get; private set; }

    public string? ApprovedBy { get; private set; }

    public DateTimeOffset? ClosedAt { get; private set; }

    public DateTimeOffset DueBy => OpenedAt + (Priority == CasePriority.High ? HighPrioritySla : NormalSla);

    public bool IsClosed => Status is CaseStatus.Released or CaseStatus.ConfirmedFraud;

    public bool IsOverdue(DateTimeOffset now) => !IsClosed && now > DueBy;

    public static ReviewCase Restore(
        Guid paymentId, CasePriority priority, DateTimeOffset openedAt, CaseStatus status, string? assignedTo,
        CaseAction? proposedAction, string? proposedBy, string? approvedBy, DateTimeOffset? closedAt) =>
        new()
        {
            PaymentId = paymentId,
            Priority = priority,
            OpenedAt = openedAt,
            Status = status,
            AssignedTo = assignedTo,
            ProposedAction = proposedAction,
            ProposedBy = proposedBy,
            ApprovedBy = approvedBy,
            ClosedAt = closedAt,
        };

    public void Assign(string analyst)
    {
        Require(Status is CaseStatus.Open or CaseStatus.Assigned, "Only open cases can be assigned.");
        AssignedTo = analyst;
        Status = CaseStatus.Assigned;
    }

    public void Propose(string analyst, CaseAction action)
    {
        Require(Status == CaseStatus.Assigned, "Assign the case before proposing an outcome.");
        Require(AssignedTo == analyst, $"The case is assigned to {AssignedTo}, not {analyst}.");
        ProposedAction = action;
        ProposedBy = analyst;
        Status = CaseStatus.AwaitingApproval;
    }

    public void Approve(string approver, DateTimeOffset at)
    {
        Require(Status == CaseStatus.AwaitingApproval, "There is no proposal to approve.");
        Require(!string.Equals(approver, ProposedBy, StringComparison.Ordinal), "Four-eyes control: you cannot approve your own proposal.");
        ApprovedBy = approver;
        ClosedAt = at;
        Status = ProposedAction == CaseAction.Release ? CaseStatus.Released : CaseStatus.ConfirmedFraud;
    }

    public void Reject(string approver)
    {
        Require(Status == CaseStatus.AwaitingApproval, "There is no proposal to reject.");
        Require(!string.Equals(approver, ProposedBy, StringComparison.Ordinal), "Four-eyes control: you cannot reject your own proposal.");
        ProposedAction = null;
        ProposedBy = null;
        Status = CaseStatus.Assigned;
    }

    private static void Require(bool condition, string message)
    {
        if (!condition)
        {
            throw new CaseRuleException(message);
        }
    }
}
