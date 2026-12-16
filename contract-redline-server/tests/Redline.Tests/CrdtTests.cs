using Redline.Core.Crdt;
using Redline.Sim;

namespace Redline.Tests;

public class CrdtTests
{
    private static readonly Op Draft = new InsertOp(new OpId(0, 1), "draft", null, null, Side.Right, "The Goods are sold.");

    private static (DraftSession Buyer, DraftSession Seller) Sides(Op? draft = null) =>
        (new DraftSession(1, "buyer", [draft ?? Draft]), new DraftSession(2, "seller", [draft ?? Draft]));

    private static void Sync(params DraftSession[] sessions)
    {
        foreach (var from in sessions)
        {
            foreach (var to in sessions.Where(s => s != from))
            {
                to.Receive(from.Outbox);
            }
        }

        Assert.Single(sessions.Select(s => s.Document.Fingerprint()).Distinct());
    }

    [Theory]
    [InlineData(2, 400, 11)]
    [InlineData(3, 300, 12)]
    [InlineData(5, 300, 13)]
    [InlineData(8, 250, 14)]
    public void Copies_converge_over_a_network_that_delays_repeats_and_reorders(int people, int rounds, int seed)
    {
        for (var i = 0; i < 10; i++)
        {
            var result = Negotiation.Run(people, rounds, (seed * 100) + i);
            Assert.True(result.Converged, $"seed {(seed * 100) + i}");
            Assert.True(result.Duplicates > 0 && result.MostBuffered > 0, "The network was too kind to prove anything.");

            var reference = new ReferenceDocument();
            result.Log.ToList().ForEach(reference.Apply);
            Assert.Equal(reference.Fingerprint(), result.Fingerprint);
        }
    }

    [Fact]
    public void Words_typed_at_the_same_place_at_the_same_time_do_not_interleave()
    {
        var (buyer, seller) = Sides();
        foreach (var (session, word) in new[] { (buyer, "new "), (seller, "used ") })
        {
            for (var i = 0; i < word.Length; i++)
            {
                session.Insert(4 + i, word[i].ToString());
            }
        }

        Sync(buyer, seller);
        Assert.Matches("^The (new used|used new) Goods are sold\\.$", buyer.Document.ScreenText());
    }

    [Fact]
    public void Words_typed_backwards_do_not_interleave_either()
    {
        // The case where the older RGA algorithm shuffles letters together.
        var (buyer, seller) = Sides();
        foreach (var (session, word) in new[] { (buyer, "new "), (seller, "used ") })
        {
            foreach (var letter in word.Reverse())
            {
                session.Insert(4, letter.ToString());
            }
        }

        Sync(buyer, seller);
        Assert.Matches("^The (new used|used new) Goods are sold\\.$", buyer.Document.ScreenText());
    }

    [Fact]
    public void Typing_forwards_extends_one_run()
    {
        var (buyer, _) = Sides();
        for (var i = 0; i < 500; i++)
        {
            buyer.Insert(4 + i, "a");
        }

        // The draft in two pieces and one run for all 500 keystrokes.
        Assert.Equal(3, buyer.Document.RunCount);
        Assert.Single(buyer.Document.Changes());
    }

    [Fact]
    public void An_operation_waits_for_what_it_refers_to()
    {
        var (buyer, seller) = Sides();
        buyer.Insert(4, "new ");
        seller.Receive(buyer.Outbox);
        seller.Insert(8, "red ");
        var late = new ContractDocument();

        Assert.Equal(ApplyResult.Buffered, late.Apply(seller.Outbox[0]));
        Assert.Equal(ApplyResult.Buffered, late.Apply(buyer.Outbox[0]));
        Assert.Equal(2, late.BufferedCount);
        Assert.Equal(ApplyResult.Applied, late.Apply(Draft));

        Assert.Equal(0, late.BufferedCount);
        Assert.Equal("The new red Goods are sold.", late.ScreenText());
        Assert.Equal(ApplyResult.Duplicate, late.Apply(Draft));
    }

    [Fact]
    public void Deleting_agreed_text_only_strikes_it_until_the_other_side_accepts()
    {
        var (buyer, seller) = Sides();
        var change = buyer.Delete(4, 6)!.Value;
        Sync(buyer, seller);
        Assert.Equal("The Goods are sold.", seller.Document.AgreedText());
        Assert.Equal("The are sold.", seller.Document.ProposedText());

        seller.Accept(change);
        Sync(buyer, seller);
        Assert.Equal("The are sold.", buyer.Document.AgreedText());
        Assert.Equal("The are sold.", buyer.Document.ScreenText());
    }

    [Fact]
    public void A_rejected_replacement_puts_the_old_words_back()
    {
        var (buyer, seller) = Sides();
        var change = buyer.Replace(4, 5, "Services");
        Assert.Equal("The GoodsServices are sold.", buyer.Document.ScreenText());
        Sync(buyer, seller);

        seller.Reject(change);
        Sync(buyer, seller);
        Assert.Equal("The Goods are sold.", buyer.Document.ScreenText());
        Assert.Equal(ChangeStatus.Rejected, buyer.Document.FindChange(change)!.Status);
    }

    [Fact]
    public void Accepting_covers_only_the_wording_the_reviewer_had_seen()
    {
        var (buyer, seller) = Sides();
        var change = buyer.Insert(4, "new ");
        Sync(buyer, seller);

        buyer.Insert(8, "uninspected ");
        seller.Accept(change);
        Sync(buyer, seller);

        Assert.Equal("The new Goods are sold.", buyer.Document.AgreedText());
        Assert.Equal("The new uninspected Goods are sold.", buyer.Document.ProposedText());
        Assert.Equal(ChangeStatus.PartlyDecided, buyer.Document.FindChange(change)!.Status);
    }

    [Fact]
    public void Colleagues_who_decide_differently_at_once_leave_a_dispute_that_either_can_settle()
    {
        var (buyer, seller) = Sides();
        var partner = new DraftSession(3, "seller", [Draft]);
        var change = buyer.Insert(4, "new ");
        Sync(buyer, seller, partner);

        seller.Accept(change);
        partner.Reject(change);
        Sync(buyer, seller, partner);
        Assert.Equal(ChangeStatus.Disputed, buyer.Document.FindChange(change)!.Status);
        Assert.Equal("The Goods are sold.", buyer.Document.AgreedText());

        partner.Accept(change);
        Sync(buyer, seller, partner);
        Assert.Equal(ChangeStatus.Accepted, buyer.Document.FindChange(change)!.Status);
        Assert.Equal("The new Goods are sold.", buyer.Document.AgreedText());
    }

    [Fact]
    public void Striking_your_own_proposal_withdraws_it()
    {
        var (buyer, seller) = Sides();
        var change = buyer.Insert(4, "new ");
        buyer.Delete(4, 4);
        Sync(buyer, seller);
        Assert.Equal("The Goods are sold.", seller.Document.ScreenText());
        Assert.Equal(ChangeStatus.Withdrawn, seller.Document.FindChange(change)!.Status);
    }

    [Fact]
    public void Withdrawing_too_late_becomes_a_proposal_to_delete()
    {
        // The seller accepts while the buyer, offline, takes the words back. Agreed text must not vanish.
        var (buyer, seller) = Sides();
        var change = buyer.Insert(4, "new ");
        Sync(buyer, seller);
        seller.Accept(change);
        buyer.Delete(4, 4);
        Sync(buyer, seller);

        Assert.Equal("The new Goods are sold.", buyer.Document.AgreedText());
        var segment = Assert.Single(buyer.Document.Segments(), s => s.State == TextState.Struck);
        Assert.Equal("new ", segment.Text);
    }

    [Fact]
    public void Striking_the_other_sides_proposal_marks_it_contested()
    {
        var (buyer, seller) = Sides();
        buyer.Insert(4, "new ");
        Sync(buyer, seller);
        seller.Delete(4, 4);
        Sync(buyer, seller);
        var segment = Assert.Single(buyer.Document.Segments(), s => s.State == TextState.Contested);
        Assert.Equal(("new ", "buyer", "seller"), (segment.Text, segment.ProposedBy, segment.StruckBy));
        Assert.Equal("The Goods are sold.", buyer.Document.ProposedText());
    }

    [Fact]
    public void Both_sides_can_strike_the_same_words_and_a_second_strike_is_a_no_op()
    {
        var (buyer, seller) = Sides();
        buyer.Delete(4, 6);
        Assert.Null(buyer.Delete(4, 6));
        var theirs = seller.Delete(0, 10)!.Value;
        Sync(buyer, seller);
        buyer.Accept(theirs);
        Sync(buyer, seller);
        Assert.Equal("are sold.", seller.Document.AgreedText());
    }

    [Fact]
    public void An_edit_after_a_decision_starts_a_new_change()
    {
        var (buyer, seller) = Sides();
        var first = buyer.Insert(4, "new ");
        Sync(buyer, seller);
        seller.Accept(first);
        Sync(buyer, seller);
        Assert.NotEqual(first, buyer.Insert(8, "red "));
    }

    [Fact]
    public void Characters_outside_the_basic_plane_cannot_be_cut_in_half()
    {
        var (buyer, seller) = Sides();
        buyer.Insert(0, "📎 ");
        Assert.Throws<ArgumentException>(() => buyer.Insert(1, "x"));
        Assert.Throws<ArgumentException>(() => buyer.Delete(1, 1));
        Assert.Throws<ArgumentException>(() => buyer.Insert(0, "\ud83d"));
        Sync(buyer, seller);
        Assert.Equal("📎 The Goods are sold.", seller.Document.ScreenText());
    }

    [Fact]
    public void Replacing_words_that_were_only_proposed_puts_the_new_ones_in_their_place()
    {
        var (buyer, _) = Sides();
        buyer.Insert(4, "new ");
        buyer.Replace(4, 3, "old");
        Assert.Equal("The old Goods are sold.", buyer.Document.ScreenText());
    }

    [Fact]
    public void Positions_outside_the_text_are_refused()
    {
        var (buyer, _) = Sides();
        Assert.Throws<ArgumentOutOfRangeException>(() => buyer.Insert(20, "x"));
        Assert.Throws<ArgumentOutOfRangeException>(() => buyer.Delete(15, 10));
        Assert.Empty(buyer.Outbox);
    }
}
