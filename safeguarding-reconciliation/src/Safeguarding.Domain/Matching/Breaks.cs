using System.Globalization;

namespace Safeguarding.Domain.Matching;

public enum BreakKind
{
    /// <summary>Too early to worry: the scheme has not had time to settle.</summary>
    InTransit,

    /// <summary>In the cashbook and late to reach the bank.</summary>
    Overdue,

    /// <summary>On the statement with nothing in the cashbook.</summary>
    NotInCashbook,

    /// <summary>The same reference on both sides, for different amounts.</summary>
    AmountDiffers,

    /// <summary>A second copy of a bank line that has already been matched.</summary>
    BankDuplicate,

    /// <summary>A settlement line that could be made up in more than one way.</summary>
    AmbiguousBatch,
}

public enum Side
{
    Cashbook,
    Bank,
}

/// <param name="AgeDays">Working days since the item was booked.</param>
public sealed record Break(
    Side Side, long ItemId, string Account, BreakKind Kind, long Pence, int AgeDays, string Reference, string Note)
{
    /// <summary>In transit is expected. Everything else needs somebody to look at it.</summary>
    public bool NeedsAction => Kind != BreakKind.InTransit;
}

/// <summary>Turns leftover items into a work list that says what probably happened and what to do about it.</summary>
public sealed class BreakClassifier(UkCalendar calendar)
{
    /// <param name="alreadyMatched">True when a line with this account, reference and amount was matched before.</param>
    public IReadOnlyList<Break> Classify(
        DateOnly day, MatchResult result, Func<string, string, long, bool> alreadyMatched)
    {
        var refusals = result.Refusals.ToDictionary(r => r.BankId);
        var cashByReference = result.OpenCash.Where(c => c.Reference.Length > 0)
            .ToLookup(c => (c.Account, References.Normalise(c.Reference)));
        var bankByReference = result.OpenBank.Where(b => b.Reference.Length > 0)
            .ToLookup(b => (b.Account, References.Normalise(b.Reference)));
        var breaks = new List<Break>();

        foreach (var item in result.OpenCash)
        {
            var age = calendar.WorkingDaysBetween(item.Day, day);
            var twin = bankByReference[(item.Account, References.Normalise(item.Reference))].FirstOrDefault();
            var (kind, note) = twin is not null
                ? (BreakKind.AmountDiffers, Difference(item.Pence, twin.Pence))
                : age <= AllowedDays(item.Scheme)
                    ? (BreakKind.InTransit, "Expected to settle.")
                    : (BreakKind.Overdue, item.Pence > 0
                        ? "Customer credited but the money has not arrived. Chase the sender or reverse the credit."
                        : "Payment has not left the account. Check whether it was rejected or never sent.");
            breaks.Add(new Break(Side.Cashbook, item.Id, item.Account, kind, item.Pence, age, item.Reference, note));
        }

        foreach (var line in result.OpenBank)
        {
            var age = calendar.WorkingDaysBetween(line.Day, day);
            var twin = cashByReference[(line.Account, References.Normalise(line.Reference))].FirstOrDefault();
            var (kind, note) = twin is not null
                ? (BreakKind.AmountDiffers, Difference(twin.Pence, line.Pence))
                : refusals.TryGetValue(line.Id, out var refusal)
                    ? (BreakKind.AmbiguousBatch, Explain(refusal))
                    : line.Reference.Length > 0 && alreadyMatched(line.Account, line.Reference, line.Pence)
                        ? (BreakKind.BankDuplicate, "The bank has booked this twice. Ask it to reverse the copy.")
                        : (BreakKind.NotInCashbook, line.Pence > 0
                            ? "Unknown credit. Treat it as a customer's money until its owner is found."
                            : "Unknown debit. The firm must replace this money today and then query it.");
            breaks.Add(new Break(Side.Bank, line.Id, line.Account, kind, line.Pence, age, line.Reference, note));
        }
        return [.. breaks.OrderByDescending(b => b.NeedsAction).ThenByDescending(b => b.AgeDays)
            .ThenByDescending(b => Math.Abs(b.Pence)).ThenBy(b => b.Side).ThenBy(b => b.ItemId)];
    }

    /// <summary>How many working days a payment may stay open before it counts as late.</summary>
    public static int AllowedDays(Scheme scheme) => scheme switch
    {
        Scheme.Card => 2,
        Scheme.Bacs => 2,
        _ => 0,
    };

    /// <summary>
    /// Swapping two neighbouring digits always changes a number by a multiple of nine, so that is worth saying.
    /// </summary>
    private static string Difference(long cashbook, long bank)
    {
        var gap = Math.Abs(cashbook - bank);
        var text = string.Create(
            CultureInfo.InvariantCulture, $"Cashbook {cashbook / 100m:0.00}, bank {bank / 100m:0.00}.");
        return SwappedDigits(cashbook, bank) ? $"{text} Two digits look swapped."
            : gap < 100 ? $"{text} Less than £1 apart."
            : text;
    }

    internal static bool SwappedDigits(long a, long b)
    {
        var x = Math.Abs(a).ToString(CultureInfo.InvariantCulture);
        var y = Math.Abs(b).ToString(CultureInfo.InvariantCulture);
        if (x.Length != y.Length || (a - b) % 9 != 0 || a == b)
        {
            return false;
        }
        var wrong = Enumerable.Range(0, x.Length).Where(i => x[i] != y[i]).ToList();
        return wrong is [var i, var j] && j == i + 1 && x[i] == y[j] && x[j] == y[i];
    }

    private static string Explain(Refusal refusal) => refusal.Reason switch
    {
        RefusalReason.SeveralAnswers => "More than one set of receipts adds up to this. Ask the acquirer for the list.",
        RefusalReason.Contested => "Another settlement line claims the same receipts. Ask the acquirer for the lists.",
        _ => string.Create(
            CultureInfo.InvariantCulture,
            $"One set of receipts adds up, but about {refusal.ExpectedCoincidences:0.0#} wrong sets would too by luck."),
    };
}
