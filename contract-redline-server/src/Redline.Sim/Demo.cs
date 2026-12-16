using Redline.Core.Crdt;
using Redline.Core.Review;

namespace Redline.Sim;

/// <summary>A short negotiation between two firms, one of them on a train with no signal.</summary>
public static class Demo
{
    public const string Draft =
        """
        1. "Term" means the period of 24 months from the date of this agreement.
        2. The Supplier shall deliver the Goods within 30 days of each order.
        3. Either party may end this agreement during the Term by giving 60 days' notice.
        4. The Supplier's total liability is limited to £100,000, subject to clause 5.
        5. Nothing in this agreement limits liability for fraud.
        """;

    public static void Run(TextWriter output)
    {
        ArgumentNullException.ThrowIfNull(output);
        Op start = new InsertOp(new OpId(0, 1), "draft", null, null, Side.Right, Draft);
        var buyer = new DraftSession(1, "Buyer", [start]);
        var seller = new DraftSession(2, "Seller", [start]);

        output.WriteLine("Both sides are offline.");
        var days = Swap(buyer, "30 days", "14 days");
        Swap(buyer, "£100,000", "£500,000");
        var notice = Swap(seller, "60 days' notice", "90 days' notice");
        Strike(seller, "1. \"Term\" means the period of 24 months from the date of this agreement.\n");
        Strike(seller, "\n5. Nothing in this agreement limits liability for fraud.");
        Sync(buyer, seller);
        Show("They reconnect. Both copies show the same redline:");

        output.WriteLine("Knock-on problems if every open change were accepted:");
        foreach (var issue in ContractChecks.Introduced(buyer.Document.AgreedText(), buyer.Document.ProposedText()))
        {
            output.WriteLine($"  {issue.Kind}: {issue.Message}");
        }

        output.WriteLine();
        output.WriteLine("The Seller accepts 14 days while the Buyer, offline, adds to the same change.");
        var at = buyer.Document.ScreenText().IndexOf("14 days", StringComparison.Ordinal) + "14 days".Length;
        AddTo(buyer, days, at, " (time being of the essence)");
        seller.Accept(days);
        buyer.Accept(notice);
        Sync(buyer, seller);
        Show("Only the wording the Seller had seen is agreed:");
        output.WriteLine($"Agreed text of clause 2: {buyer.Document.AgreedText().Split('\n')[1]}");

        void Show(string heading)
        {
            output.WriteLine(heading);
            output.WriteLine();
            output.WriteLine(RedlineRenderer.ToText(buyer.Document.Segments()));
            output.WriteLine();
            output.WriteLine($"Copies identical: {buyer.Document.Fingerprint() == seller.Document.Fingerprint()}");
            output.WriteLine();
        }
    }

    private static OpId Swap(DraftSession who, string from, string to) =>
        who.Replace(who.Document.ScreenText().IndexOf(from, StringComparison.Ordinal), from.Length, to);

    private static void Strike(DraftSession who, string text) =>
        who.Delete(who.Document.ScreenText().IndexOf(text, StringComparison.Ordinal), text.Length);

    /// <summary>Types into an existing change, as an editor does when the cursor is still inside it.</summary>
    private static void AddTo(DraftSession who, OpId change, int at, string text)
    {
        who.Reopen(change, at);
        who.Insert(at, text);
    }

    private static void Sync(DraftSession a, DraftSession b)
    {
        b.Receive(a.Outbox);
        a.Receive(b.Outbox);
        a.Confirm(long.MaxValue);
        b.Confirm(long.MaxValue);
    }
}
