using Promotions.Core.Pricing;

namespace Promotions.Tests;

public class PennyAllocatorTests
{
    [Fact]
    public void Leftover_pence_go_to_the_largest_remainders() =>
        Assert.Equal([34, 33, 33], PennyAllocator.Allocate(100, [1, 1, 1], [100, 100, 100]));

    [Fact]
    public void What_does_not_fit_under_a_cap_moves_to_the_others() =>
        Assert.Equal([10, 90], PennyAllocator.Allocate(100, [500, 500], [10, 500]));

    [Fact]
    public void Too_much_for_the_caps_is_an_error() =>
        Assert.Throws<ArgumentException>(() => PennyAllocator.Allocate(100, [1, 1], [10, 10]));

    [Fact]
    public void Always_adds_up_and_never_breaks_a_cap()
    {
        var random = new Random(3);
        for (var round = 0; round < 5000; round++)
        {
            var size = random.Next(1, 9);
            var weights = Enumerable.Range(0, size).Select(_ => (long)random.Next(0, 1000)).ToArray();
            var caps = Enumerable.Range(0, size).Select(_ => (long)random.Next(0, 500)).ToArray();
            var amount = random.NextInt64(0, caps.Sum() + 1);
            var shares = PennyAllocator.Allocate(amount, weights, caps);
            Assert.Equal(amount, shares.Sum());
            Assert.All(shares.Zip(caps), p => Assert.InRange(p.First, 0, p.Second));
        }
    }
}
