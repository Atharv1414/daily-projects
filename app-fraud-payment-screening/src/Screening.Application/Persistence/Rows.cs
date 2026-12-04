using Screening.Domain;

namespace Screening.Application.Persistence;

public sealed class CustomerRow
{
    public long Id { get; set; }

    public required string Name { get; set; }

    public required string SortCode { get; set; }

    public required string AccountNumber { get; set; }

    public int BirthYear { get; set; }

    public bool Vulnerable { get; set; }
}

/// <summary>
/// Stands in for the Confirmation of Payee network: the account holder names that receiving banks would return,
/// plus the sending bank's own intelligence (confirmed mule flag).
/// </summary>
public sealed class DirectoryAccountRow
{
    public long Id { get; set; }

    public required string SortCode { get; set; }

    public required string AccountNumber { get; set; }

    public required string HolderName { get; set; }

    public AccountKind Kind { get; set; }

    public required string Psp { get; set; }

    public bool ConfirmedMule { get; set; }

    public DateTimeOffset? ConfirmedMuleAt { get; set; }
}

public enum PaymentStatus
{
    Released,
    Held,
    Blocked,
    ReleasedAfterReview,
    Stopped,
}

public sealed class PaymentRow
{
    public Guid Id { get; set; }

    public long CustomerId { get; set; }

    public required string IdempotencyKey { get; set; }

    public required string PayeeSortCode { get; set; }

    public required string PayeeAccountNumber { get; set; }

    public required string PayeeName { get; set; }

    public AccountKind PayeeKind { get; set; }

    public long AmountPence { get; set; }

    public required string Reference { get; set; }

    public PaymentChannel Channel { get; set; }

    public bool NewDevice { get; set; }

    public DateTimeOffset SubmittedAt { get; set; }

    public PaymentStatus Status { get; set; }

    public int Score { get; set; }

    public CopOutcome CopOutcome { get; set; }

    public double CopSimilarity { get; set; }

    /// <summary>Comma-separated signal codes, for reporting without parsing JSON.</summary>
    public required string SignalCodes { get; set; }

    public required string SignalsJson { get; set; }

    public int Version { get; set; }
}

public sealed class CaseRow
{
    public long Id { get; set; }

    public Guid PaymentId { get; set; }

    public CasePriority Priority { get; set; }

    public CaseStatus Status { get; set; }

    public DateTimeOffset OpenedAt { get; set; }

    public DateTimeOffset DueBy { get; set; }

    public string? AssignedTo { get; set; }

    public CaseAction? ProposedAction { get; set; }

    public string? ProposedBy { get; set; }

    public string? ApprovedBy { get; set; }

    public DateTimeOffset? ClosedAt { get; set; }

    public int Version { get; set; }
}

/// <summary>Append-only history of every action on a case.</summary>
public sealed class CaseNoteRow
{
    public long Id { get; set; }

    public long CaseId { get; set; }

    public DateTimeOffset At { get; set; }

    public required string Actor { get; set; }

    public required string Action { get; set; }

    public required string Detail { get; set; }
}

public sealed class ClaimRow
{
    public long Id { get; set; }

    public long CustomerId { get; set; }

    public DateTimeOffset ReportedAt { get; set; }

    public required string PaymentIds { get; set; }

    public bool Eligible { get; set; }

    public long ClaimedPence { get; set; }

    public long ReimbursedPence { get; set; }

    public long ExcessPence { get; set; }

    public long SendingSharePence { get; set; }

    public required string ReceivingSharesJson { get; set; }

    public required string NotesJson { get; set; }

    public DateOnly DecideBy { get; set; }

    public required string CreatedBy { get; set; }
}
