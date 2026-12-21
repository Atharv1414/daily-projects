using System.Globalization;
using System.Text;
using Safeguarding.Domain.Matching;

namespace Safeguarding.Application.Services;

/// <summary>The page a finance manager signs: the answer first, then the workings, then the work list.</summary>
public static class DayReport
{
    private const int MostBreaks = 25;

    public static string Markdown(
        RunSummary run, IReadOnlyDictionary<MatchRule, int> rules, IReadOnlyList<Break> breaks, int totalBreaks)
    {
        var p = run.Position;
        var text = new StringBuilder();
        text.Append(CultureInfo.InvariantCulture, $"# Safeguarding reconciliation, {run.Day:d MMMM yyyy}\n\n");
        text.Append(p.Shortfall > 0
            ? $"**Shortfall of {Pounds(p.Shortfall)}.** Pay this in from the firm's own money today.\n\n"
            : $"**Customers are fully covered**, with {Pounds(p.Surplus)} to spare.\n\n");

        text.Append("| | |\n|---|---:|\n");
        Row("Owed to customers in credit", p.Requirement.Owed);
        Row("Cashbook balance", p.CashbookBalance);
        Row("less receipts the bank has not booked", -p.ReceiptsNotBanked);
        Row("less debits nobody can explain", -p.UnexplainedDebits);
        Row("**Money that can be counted on**", p.Resource);
        Row("Bank balance", p.BankBalance);
        Row("less payments still to leave", -p.PaymentsNotLeft);
        Row("less credits nobody can explain", -p.UnexplainedCredits);
        Row("**The same figure from the bank's side**", p.ResourceFromBank);

        if (p.Requirement.Overdrawn > 0)
        {
            text.Append(CultureInfo.InvariantCulture,
                $"\nCustomers overdrawn: {p.Requirement.CustomersOverdrawn}, by {Pounds(p.Requirement.Overdrawn)} in total. That is not set against what the others are owed.\n");
        }

        text.Append("\n## How bank lines were matched\n\n");
        foreach (var (rule, count) in rules.OrderBy(r => r.Key))
        {
            text.Append(CultureInfo.InvariantCulture, $"- {rule}: {count}\n");
        }

        text.Append(CultureInfo.InvariantCulture, $"\n## Open items ({totalBreaks})\n\n");
        text.Append("| Side | Kind | Amount | Days | Reference | Note |\n|---|---|---:|---:|---|---|\n");
        foreach (var b in breaks.Take(MostBreaks))
        {
            text.Append(CultureInfo.InvariantCulture,
                $"| {b.Side} | {b.Kind} | {Pounds(b.Pence)} | {b.AgeDays} | {b.Reference.Replace("|", "\\|", StringComparison.Ordinal)} | {b.Note} |\n");
        }
        text.Append(CultureInfo.InvariantCulture,
            $"\nVersion {run.Version}, run by {run.RunBy}. Input fingerprint `{run.InputDigest[..16]}`.\n");
        return text.ToString();

        void Row(string label, long pence) => text.Append(CultureInfo.InvariantCulture, $"| {label} | {Pounds(pence)} |\n");
    }

    public static string Pounds(long pence) => string.Create(
        CultureInfo.InvariantCulture, $"{(pence < 0 ? "-" : "")}£{Math.Abs(pence) / 100m:#,##0.00}");
}
