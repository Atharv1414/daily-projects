using System.Text;
using Redline.Core.Crdt;
using Redline.Core.Review;
using Redline.Sim;

namespace Redline.Tests;

public class ReviewTests
{
    private static readonly Author Buyer = new(1, "buyer", Role.Approver);
    private static readonly Author Seller = new(2, "seller", Role.Approver);

    private static ContractDocument Document(params Op[] more)
    {
        var document = new ContractDocument();
        document.Apply(new InsertOp(new OpId(0, 1), "draft", null, null, Side.Right, "Price 📎 £10"));
        foreach (var op in more)
        {
            Assert.Equal(ApplyResult.Applied, document.Apply(op));
        }

        return document;
    }

    private static InsertOp Typed(int replica, long counter, string party, string text = "new ", OpId? change = null) =>
        new(new OpId(replica, counter), party, change ?? new OpId(replica, counter), new OpId(0, 1), Side.Right, text);

    private static DecideOp Decision(Author who, long counter, OpId change, long through, Verdict verdict, params OpId[] supersedes) =>
        new(new OpId(who.Replica, counter), who.Party, change, through, verdict, supersedes);

    public static TheoryData<string, Op, RefusalReason> Refused => new()
    {
        { "signed as another replica", Typed(2, 1, "buyer"), RefusalReason.NotAllowed },
        { "signed as the other side", Typed(1, 1, "seller"), RefusalReason.NotAllowed },
        { "untracked insert", Typed(1, 1, "buyer") with { ChangeId = null }, RefusalReason.NotAllowed },
        { "joins a change that is not there", Typed(1, 1, "buyer", change: new OpId(2, 1)), RefusalReason.NotAllowed },
        { "skips a counter", Typed(1, 2, "buyer"), RefusalReason.Gap },
        { "counter below one", Typed(1, 0, "buyer"), RefusalReason.Malformed },
        { "empty insert", Typed(1, 1, "buyer", ""), RefusalReason.Malformed },
        { "control character", Typed(1, 1, "buyer", "a\0b"), RefusalReason.Malformed },
        { "half a surrogate pair", Typed(1, 1, "buyer", "\ud83d"), RefusalReason.Malformed },
        { "parent not arrived", Typed(1, 1, "buyer") with { Parent = new OpId(2, 9) }, RefusalReason.Gap },
        { "inside a character", Typed(1, 1, "buyer") with { Parent = new OpId(0, 7) }, RefusalReason.Malformed },
        { "before the start", Typed(1, 1, "buyer") with { Parent = null, Side = Side.Left }, RefusalReason.Malformed },
        { "delete nothing", new DeleteOp(new OpId(1, 1), "buyer", new OpId(1, 1), []), RefusalReason.Malformed },
        { "delete backwards", new DeleteOp(new OpId(1, 1), "buyer", new OpId(1, 1), [new IdRange(0, 5, 3)]), RefusalReason.Malformed },
        { "delete unseen text", new DeleteOp(new OpId(1, 1), "buyer", new OpId(1, 1), [new IdRange(0, 5, 99)]), RefusalReason.Gap },
        { "delete half a character", new DeleteOp(new OpId(1, 1), "buyer", new OpId(1, 1), [new IdRange(0, 1, 7)]), RefusalReason.Malformed },
        { "decide on nothing", Decision(Buyer, 1, new OpId(0, 1), 1, Verdict.Accept), RefusalReason.Malformed },
    };

    [Theory]
    [MemberData(nameof(Refused))]
    public void Gatekeeper_refuses(string why, Op op, RefusalReason reason)
    {
        var refusal = Gatekeeper.Check(Document(), op, Buyer);
        Assert.True(refusal is not null, why);
        Assert.Equal(reason, refusal.Reason);
    }

    [Fact]
    public void Gatekeeper_allows_ordinary_edits_but_not_from_viewers()
    {
        Assert.Null(Gatekeeper.Check(Document(), Typed(1, 1, "buyer"), Buyer));
        Assert.NotNull(Gatekeeper.Check(Document(), Typed(1, 1, "buyer"), Buyer with { Role = Role.Viewer }));
    }

    [Fact]
    public void Nobody_accepts_their_own_change_and_drafters_accept_nothing()
    {
        var change = new OpId(1, 1);
        var document = Document(Typed(1, 1, "buyer"));
        Assert.Equal(RefusalReason.NotAllowed, Gatekeeper.Check(document, Decision(Buyer, 5, change, 4, Verdict.Accept), Buyer)!.Reason);
        Assert.Equal(
            RefusalReason.NotAllowed,
            Gatekeeper.Check(document, Decision(Seller, 1, change, 4, Verdict.Accept), Seller with { Role = Role.Drafter })!.Reason);
        Assert.Equal(RefusalReason.Malformed, Gatekeeper.Check(document, Decision(Seller, 1, change, 5, Verdict.Accept), Seller)!.Reason);
        Assert.Null(Gatekeeper.Check(document, Decision(Seller, 1, change, 4, Verdict.Accept), Seller));
    }

    [Fact]
    public void An_acceptance_cannot_be_taken_back_but_a_concurrent_rejection_is_recorded()
    {
        var change = new OpId(1, 1);
        var accept = Decision(Seller, 1, change, 4, Verdict.Accept);
        var document = Document(Typed(1, 1, "buyer"), accept);
        Assert.Equal(
            RefusalReason.Conflict,
            Gatekeeper.Check(document, Decision(Seller, 2, change, 4, Verdict.Reject, accept.Id), Seller)!.Reason);

        var colleague = new Author(3, "seller", Role.Approver);
        Assert.Null(Gatekeeper.Check(document, Decision(colleague, 1, change, 4, Verdict.Reject), colleague));
    }

    [Theory]
    [InlineData("pay within 30 days", "pay within 14 days", "pay within [-30][+14] days")]
    [InlineData("", "new text", "[+new text]")]
    [InlineData("old text", "", "[-old text]")]
    [InlineData("same", "same", "same")]
    [InlineData("a b c", "a x b c", "a [+x ]b c")]
    [InlineData("The Buyer shall pay.", "The Supplier shall not pay.", "The [-Buyer][+Supplier] shall[+ not] pay.")]
    public void Word_diff_marks_what_changed(string before, string after, string expected) =>
        Assert.Equal(expected, Mark(WordDiff.Compare(before, after)));

    [Fact]
    public void Word_diff_always_rebuilds_both_texts()
    {
        var random = new Random(5);
        string Text(int words) => string.Join(' ', Enumerable.Range(0, words).Select(_ => "abcdef"[random.Next(6)]));
        for (var i = 0; i < 300; i++)
        {
            var (before, after) = (Text(random.Next(30)), Text(random.Next(30)));
            var parts = WordDiff.Compare(before, after);
            Assert.Equal(before, string.Concat(parts.Where(p => p.Kind != DiffKind.Added).Select(p => p.Text)));
            Assert.Equal(after, string.Concat(parts.Where(p => p.Kind != DiffKind.Removed).Select(p => p.Text)));
        }
    }

    [Fact]
    public void Word_diff_falls_back_to_one_replacement_for_texts_with_nothing_in_common()
    {
        var before = string.Join('\n', Enumerable.Range(0, 3_000).Select(i => $"a{i}"));
        var after = string.Join('\t', Enumerable.Range(0, 3_000).Select(i => $"b{i}"));
        Assert.Equal([DiffKind.Removed, DiffKind.Added], WordDiff.Compare(before, after).Select(p => p.Kind));
    }

    [Fact]
    public void Checks_find_structural_problems()
    {
        const string Text =
            """
            1. "Goods" means the items ordered.
            2. "Site" means the warehouse.
            2. The Goods comply with clauses 1, 2 and 7.3.
            """;
        Assert.Equal(
            [(IssueKind.DuplicateClause, "2"), (IssueKind.BrokenReference, "7.3"), (IssueKind.UnusedDefinition, "Site")],
            ContractChecks.Check(Text).Select(i => (i.Kind, i.Subject)));
    }

    [Fact]
    public void Checks_report_only_what_the_open_changes_would_break()
    {
        var proposed = Demo.Draft
            .Replace("1. \"Term\" means the period of 24 months from the date of this agreement.", "", StringComparison.Ordinal)
            .Replace("5. Nothing in this agreement limits liability for fraud.", "", StringComparison.Ordinal);
        Assert.Empty(ContractChecks.Introduced(Demo.Draft, Demo.Draft));
        Assert.Equal(
            [(IssueKind.BrokenReference, "5"), (IssueKind.LostDefinition, "Term")],
            ContractChecks.Introduced(Demo.Draft, proposed).Select(i => (i.Kind, i.Subject)));
    }

    [Fact]
    public void Html_is_encoded()
    {
        var session = new DraftSession(1, "a\"><b>", [new InsertOp(new OpId(0, 1), "draft", null, null, Side.Right, "x")]);
        session.Insert(1, "<script>alert(1)</script>");
        var html = RedlineRenderer.ToHtml("<title>", session.Document.Segments());
        Assert.DoesNotContain("<script>", html, StringComparison.Ordinal);
        Assert.DoesNotContain("<b>", html, StringComparison.Ordinal);
        Assert.Contains("&lt;title&gt;", html, StringComparison.Ordinal);
    }

    [Fact]
    public void Demo_ends_with_identical_copies()
    {
        using var output = new StringWriter();
        Demo.Run(output);
        Assert.DoesNotContain("identical: False", output.ToString(), StringComparison.Ordinal);
        Assert.Contains("within 14 days of each order", output.ToString(), StringComparison.Ordinal);
    }

    private static string Mark(IReadOnlyList<DiffPart> parts)
    {
        var text = new StringBuilder();
        foreach (var (kind, part) in parts)
        {
            text.Append(kind switch { DiffKind.Added => $"[+{part}]", DiffKind.Removed => $"[-{part}]", _ => part });
        }

        return text.ToString();
    }
}
