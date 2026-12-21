namespace Safeguarding.Domain;

/// <summary>What the firm owes its customers, worked out one customer at a time.</summary>
/// <param name="Owed">The sum of balances above zero. This is the figure that must be protected.</param>
/// <param name="Overdrawn">The sum of balances below zero, as a positive number.</param>
public sealed record Requirement(long Owed, long Overdrawn, int CustomersInCredit, int CustomersOverdrawn)
{
    /// <summary>
    /// The tempting wrong answer. Adding every balance lets one customer's debt shrink what is held for the others,
    /// which hides a shortfall of exactly <see cref="Overdrawn"/>.
    /// </summary>
    public long NettedTotal => Owed - Overdrawn;

    public static Requirement From(IEnumerable<long> customerBalances)
    {
        long owed = 0, overdrawn = 0;
        int inCredit = 0, below = 0;
        foreach (var balance in customerBalances)
        {
            if (balance > 0)
            {
                owed = checked(owed + balance);
                inCredit++;
            }
            else if (balance < 0)
            {
                overdrawn = checked(overdrawn - balance);
                below++;
            }
        }
        return new Requirement(owed, overdrawn, inCredit, below);
    }
}

/// <summary>
/// One day's answer: is enough money in the safeguarding accounts? The resource is counted cautiously. A receipt the
/// bank has not booked is not counted, and neither is a credit nobody can explain.
/// </summary>
public sealed record Position
{
    public required Requirement Requirement { get; init; }
    public required long CashbookBalance { get; init; }
    public required long BankBalance { get; init; }

    /// <summary>In the cashbook as money in, but not yet on a statement.</summary>
    public required long ReceiptsNotBanked { get; init; }

    /// <summary>In the cashbook as money out, but still in the bank account. A positive number.</summary>
    public required long PaymentsNotLeft { get; init; }

    /// <summary>On the statement as money in, with nothing in the cashbook to explain it.</summary>
    public required long UnexplainedCredits { get; init; }

    /// <summary>On the statement as money out, with nothing in the cashbook to explain it. A positive number.</summary>
    public required long UnexplainedDebits { get; init; }

    /// <summary>The cautious resource, starting from the firm's own records.</summary>
    public long Resource => CashbookBalance - ReceiptsNotBanked - UnexplainedDebits;

    /// <summary>The same figure reached from the bank's records. The two agree whenever the proof holds.</summary>
    public long ResourceFromBank => BankBalance - PaymentsNotLeft - UnexplainedCredits;

    /// <summary>
    /// The accountant's proof. The open items must explain the whole gap between the two balances. If they do not,
    /// something was matched wrongly or lost, and no other number here can be trusted.
    /// </summary>
    public bool Proves => Resource == ResourceFromBank;

    /// <summary>Above zero: the firm may take its own money out. Below zero: customers are not fully covered.</summary>
    public long Surplus => Resource - Requirement.Owed;

    public long Shortfall => Math.Max(0, -Surplus);

    public static Position Build(
        Requirement requirement,
        long cashbookBalance,
        long bankBalance,
        IReadOnlyCollection<CashItem> openCash,
        IReadOnlyCollection<BankItem> openBank) => new()
        {
            Requirement = requirement,
            CashbookBalance = cashbookBalance,
            BankBalance = bankBalance,
            ReceiptsNotBanked = openCash.Where(i => i.Pence > 0).Sum(i => i.Pence),
            PaymentsNotLeft = -openCash.Where(i => i.Pence < 0).Sum(i => i.Pence),
            UnexplainedCredits = openBank.Where(i => i.Pence > 0).Sum(i => i.Pence),
            UnexplainedDebits = -openBank.Where(i => i.Pence < 0).Sum(i => i.Pence),
        };
}
