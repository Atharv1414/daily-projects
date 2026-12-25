using Promotions.Cli;
using Promotions.Core.Catalogues;
using Promotions.Core.Domain;
using Promotions.Core.Returns;
using static Promotions.Tests.Make;

namespace Promotions.Tests;

public class RefundTests
{
    private static readonly Catalogue Shop = new([Item("X", 300, "a"), Item("Z", 100, "a")], [CheapestFree(3)]);

    private static readonly HashSet<int> Nothing = [];

    private static Refund Return(Basket basket, HashSet<int> back, ReturnReason reason, HashSet<int>? before = null, long refunded = 0)
    {
        var engine = Engine();
        return new RefundCalculator(engine).Calculate(
            Shop, basket, engine.Price(Shop, basket), before ?? Nothing, refunded, back, reason);
    }

    [Fact]
    public void Returning_the_paid_items_of_a_three_for_two_does_not_leave_a_free_one()
    {
        var basket = Basket(("X", 2), ("Z", 1));
        Assert.Equal(500, Return(basket, [1, 2], ReturnReason.ChangedMind).RefundPence);
    }

    [Fact]
    public void Faulty_items_are_refunded_at_the_price_paid()
    {
        var refund = Return(Basket(("X", 2), ("Z", 1)), [1], ReturnReason.Faulty);
        Assert.Equal(refund.PaidShareNowPence, refund.RefundPence);
        Assert.Equal(257, refund.RefundPence);
    }

    [Fact]
    public void Refund_is_never_negative()
    {
        // Without the free one the other two still cost what was paid.
        Assert.Equal(0, Return(Basket(("X", 3)), [1], ReturnReason.ChangedMind).RefundPence);
    }

    [Theory]
    [InlineData(4)]
    [InlineData(1)]
    public void An_item_that_is_not_there_to_return_is_refused(int position) =>
        Assert.Throws<PromotionException>(() => Return(Basket(("X", 3)), [position], ReturnReason.Faulty, before: [1]));

    [Fact]
    public void Any_order_of_returns_pays_back_exactly_what_was_paid()
    {
        var random = new Random(21);
        var catalogue = DemoCatalogue.Create();
        var engine = Engine();
        var calculator = new RefundCalculator(engine);
        for (var round = 0; round < 150; round++)
        {
            var trip = Simulation.Trip(random, catalogue, 7);
            var receipt = engine.Price(catalogue, trip);
            var before = new HashSet<int>();
            var refunded = 0L;
            var order = receipt.Units.Select(u => u.Position).OrderBy(_ => random.Next()).ToList();
            while (order.Count > 0)
            {
                var back = order.Take(random.Next(1, 4)).ToHashSet();
                order.RemoveAll(back.Contains);
                var refund = calculator.Calculate(
                    catalogue, trip, receipt, before, refunded, back, (ReturnReason)random.Next(2));
                Assert.InRange(refund.RefundPence, 0, receipt.TotalPence - refunded);
                refunded += refund.RefundPence;
                before.UnionWith(back);
            }

            Assert.Equal(receipt.TotalPence, refunded);
        }
    }
}
