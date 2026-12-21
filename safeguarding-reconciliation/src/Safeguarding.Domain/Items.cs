namespace Safeguarding.Domain;

/// <summary>How money moved. It decides how long a payment may take to reach the bank.</summary>
public enum Scheme
{
    FasterPayments,
    Chaps,
    Bacs,
    Card,
}

/// <summary>
/// One line of the firm's own cashbook for a safeguarding account. Money in is positive, money out is negative.
/// Amounts are whole pence everywhere: no floating point touches money.
/// </summary>
/// <param name="Batch">Set when the firm sent this payment inside a file that the bank books as one line.</param>
public sealed record CashItem(
    long Id,
    string Account,
    DateOnly Day,
    DateTime BookedAt,
    Scheme Scheme,
    long Pence,
    string Reference,
    string? Batch);

/// <summary>One booked line of the bank's statement for a safeguarding account.</summary>
public sealed record BankItem(
    long Id,
    string Account,
    DateOnly Day,
    Scheme Scheme,
    long Pence,
    string Reference,
    string Narrative);
