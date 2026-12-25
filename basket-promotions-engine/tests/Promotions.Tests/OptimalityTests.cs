using Promotions.Cli;
using Promotions.Core.Catalogues;
using Promotions.Core.Domain;
using Promotions.Core.Pricing;
using static Promotions.Tests.Make;

namespace Promotions.Tests;

public class OptimalityTests
{
    private static readonly string[] Tags = ["a", "b", "c"];

    /// <summary>Random shops and baskets: the engine must match exhaustive search to the penny.</summary>
    [Theory]
    [InlineData(1)]
    [InlineData(2)]
    [InlineData(3)]
    [InlineData(4)]
    public void Matches_exhaustive_search_on_random_catalogues(int seed)
    {
        var random = new Random(seed);
        for (var round = 0; round < 150; round++)
        {
            var catalogue = RandomCatalogue(random);
            var basket = RandomBasket(random, catalogue);
            var priced = Engine().Price(catalogue, basket);
            Assert.True(priced.ProvenOptimal);
            Assert.Equal(new BruteForce(catalogue, basket).CheapestTotal(), priced.TotalPence);
        }
    }

    [Fact]
    public void Matches_exhaustive_search_on_the_demo_catalogue()
    {
        var random = new Random(99);
        var catalogue = DemoCatalogue.Create();
        for (var round = 0; round < 60; round++)
        {
            var trip = Simulation.Trip(random, catalogue, 5);
            Assert.Equal(new BruteForce(catalogue, trip).CheapestTotal(), Engine().Price(catalogue, trip).TotalPence);
        }
    }

    [Fact]
    public void Never_costs_more_than_catalogue_order_even_when_the_limits_are_tiny()
    {
        var random = new Random(7);
        var catalogue = DemoCatalogue.Create();
        var hurried = Engine(new SolverLimits(BundlesPerOffer: 30, ComponentWork: 20, ConstrainedNodes: 5));
        var unproven = 0;
        for (var round = 0; round < 200; round++)
        {
            var trip = Simulation.Trip(random, catalogue, 25);
            var quick = hurried.Price(catalogue, trip);
            var best = Engine().Price(catalogue, trip);
            Assert.InRange(quick.TotalPence, best.TotalPence, hurried.Price(catalogue, trip, PricingStrategy.Priority).TotalPence);
            Assert.True(quick.TotalPence - quick.GapPence <= best.TotalPence, "The stated gap must cover the true optimum.");
            Assert.True(!quick.ProvenOptimal || quick.TotalPence == best.TotalPence);
            unproven += quick.ProvenOptimal ? 0 : 1;
        }

        Assert.True(unproven > 20, "The limits were meant to bite.");
    }

    [Fact]
    public void Basket_order_does_not_change_the_total()
    {
        var random = new Random(11);
        var catalogue = DemoCatalogue.Create();
        for (var round = 0; round < 50; round++)
        {
            var trip = Simulation.Trip(random, catalogue, 12);
            var turned = trip with { Lines = [.. trip.Lines.Reverse()] };
            Assert.Equal(Engine().Price(catalogue, trip).TotalPence, Engine().Price(catalogue, turned).TotalPence);
        }
    }

    [Fact]
    public void Receipts_always_add_up()
    {
        var random = new Random(5);
        var catalogue = DemoCatalogue.Create();
        for (var round = 0; round < 300; round++)
        {
            var priced = Engine().Price(catalogue, Simulation.Trip(random, catalogue, 15));
            Assert.Equal(priced.TotalPence, priced.Units.Sum(u => u.PaidPence));
            Assert.Equal(priced.SavingPence, priced.Applied.Sum(a => a.SavingPence));
            Assert.All(priced.Units, u => Assert.InRange(u.PaidPence, 0, u.ShelfPence));
        }
    }

    private static Catalogue RandomCatalogue(Random random)
    {
        var products = Enumerable.Range(0, 5)
            .Select(i => new Product(
                $"P{i}",
                $"P{i}",
                random.Next(40, 400),
                "test",
                Tags.Where(_ => random.NextDouble() < 0.5).ToList(),
                random.NextDouble() < 0.2,
                random.NextDouble() < 0.2 ? 3m : 0m))
            .ToList();
        var offers = Enumerable.Range(0, random.Next(2, 5)).Select(i => RandomOffer(random, $"O{i}")).ToList();
        return new Catalogue(products, offers);
    }

    private static Offer RandomOffer(Random random, string id)
    {
        Selector Pool() => Selector.Tag(Tags[random.Next(3)]);
        int? limit = random.NextDouble() < 0.3 ? 1 : null;
        return random.Next(7) switch
        {
            0 => new MultiBuyOffer { Id = id, Name = id, Pool = Pool(), Quantity = random.Next(2, 4), PricePence = random.Next(100, 500), MaxPerBasket = limit },
            1 => new CheapestDiscountedOffer { Id = id, Name = id, Pool = Pool(), Quantity = random.Next(2, 4), PercentOff = random.Next(1, 101), MaxPerBasket = limit },
            2 => new BuyGetOffer { Id = id, Name = id, Buy = Pool(), Get = Pool(), BuyQuantity = random.Next(1, 3), PercentOff = random.Next(1, 101), MaxPerBasket = limit },
            3 => new MealDealOffer { Id = id, Name = id, Slots = [Pool(), Pool(), Pool()], PricePence = random.Next(200, 600), MaxPerBasket = limit },
            4 => new ReducedPriceOffer { Id = id, Name = id, Pool = Pool(), PercentOff = random.Next(1, 60), MaxPerBasket = limit },
            5 => new SpendAndSaveOffer { Id = id, Name = id, MinimumSpendPence = random.Next(300, 1200), SavePence = random.Next(20, 290) },
            _ => new BasketPercentOffer { Id = id, Name = id, PercentOff = random.Next(1, 40), MinimumSpendPence = random.Next(0, 1000), Qualifying = random.NextDouble() < 0.5 ? Pool() : null },
        };
    }

    private static Basket RandomBasket(Random random, Catalogue catalogue)
    {
        var lines = Enumerable.Range(0, random.Next(1, 8))
            .Select(_ => catalogue.Products[random.Next(catalogue.Products.Count)].Sku)
            .GroupBy(s => s)
            .Select(g => new BasketLine(g.Key, g.Count()))
            .ToList();
        return new Basket(lines, (Nation)random.Next(4), Today);
    }
}
