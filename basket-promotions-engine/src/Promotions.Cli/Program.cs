using System.Globalization;
using Promotions.Cli;
using Promotions.Core.Catalogues;
using Promotions.Core.Compliance;
using Promotions.Core.Domain;
using Promotions.Core.Pricing;
using Promotions.Core.Returns;

var engine = new PricingEngine(PromotionLaw.Current);
var catalogue = DemoCatalogue.Create();
switch (args.FirstOrDefault())
{
    case "demo":
        Demo();
        return 0;
    case "simulate":
        Simulate(args.Length > 1 ? int.Parse(args[1], CultureInfo.InvariantCulture) : 20_000);
        return 0;
    default:
        Console.WriteLine("Usage: promotions demo | promotions simulate [baskets]");
        return args.Length == 0 ? 0 : 2;
}

void Demo()
{
    var day = new DateOnly(2026, 12, 16);
    var lunch = new Basket(
        [
            new("SAND-CHK", 1), new("SAND-EGG", 1), new("FRUIT-MEL", 1), new("BAR-NUT", 2), new("DRK-SMO", 2),
            new("DRK-LAT", 1), new("PIZZA-VEG", 1), new("GARLIC", 1),
        ],
        Nation.England,
        day);
    ReceiptPrinter.Print(Console.Out, "OFFERS IN CATALOGUE ORDER", engine.Price(catalogue, lunch, PricingStrategy.Priority), showProof: false);
    var best = engine.Price(catalogue, lunch);
    ReceiptPrinter.Print(Console.Out, "BEST COMBINATION", best);

    Console.WriteLine("WHY THE OTHER OFFERS WERE NOT USED");
    foreach (var o in best.Outcomes.Where(o => o.Status != OfferStatus.Applied))
    {
        Console.WriteLine($"  {o.Name,-38} {o.Detail}");
    }

    Console.WriteLine();
    var pair = new Basket([new("SAND-CHK", 1), new("DRK-SMO", 1)], Nation.England, day);
    Console.WriteLine($"CHEAPER WITH MORE: sandwich and smoothie cost {Money.Format(engine.Price(catalogue, pair).TotalPence)}");
    foreach (var s in new FreeItemFinder(engine).Find(catalogue, pair))
    {
        Console.WriteLine($"  add {s.Name,-26} and pay {Money.Format(s.NewTotalPence)} ({Money.Format(s.ExtraPence)})");
    }

    Console.WriteLine();
    var drinks = new Basket([new("DRK-SMO", 2), new("DRK-WAT", 1)], Nation.England, day);
    var sale = engine.Price(catalogue, drinks);
    var refunds = new RefundCalculator(engine);
    var back = new HashSet<int> { 1, 2 };
    Console.WriteLine($"RETURNS: 3 for 2 on drinks, {Money.Format(sale.TotalPence)} paid, both smoothies come back");
    foreach (var reason in Enum.GetValues<ReturnReason>())
    {
        var refund = refunds.Calculate(catalogue, drinks, sale, new HashSet<int>(), 0, back, reason);
        Console.WriteLine($"  {reason,-12} refund {Money.Format(refund.RefundPence)}");
    }

    Console.WriteLine();
    var wine = new Basket([new("WINE-RIO", 1), new("WINE-SAU", 1)], Nation.England, day);
    foreach (var nation in new[] { Nation.England, Nation.Scotland })
    {
        Console.WriteLine($"TWO WINES IN {nation.ToString().ToUpperInvariant()}: {Money.Format(engine.Price(catalogue, wine with { Nation = nation }).TotalPence)}");
    }
}

void Simulate(int baskets)
{
    Console.WriteLine($"{baskets:N0} seeded baskets per row, one core, {Environment.ProcessorCount}-core machine");
    Console.WriteLine($"{"items",6}{"overcharged",13}{"avg extra",11}{"worst",9}{"p50 us",9}{"p99 us",10}{"max ms",9}{"unproven",10}");
    foreach (var items in new[] { 5, 10, 20, 40 })
    {
        var r = Simulation.Run(engine, catalogue, baskets, items, seed: 20261225);
        var average = r.Overcharged == 0 ? 0 : r.ExtraPence / r.Overcharged;
        Console.WriteLine(
            $"{items,6}{(double)r.Overcharged / r.Baskets,13:P1}{Money.Format(average),11}{Money.Format(r.WorstPence),9}"
            + $"{r.Percentile(0.5),9:N0}{r.Percentile(0.99),10:N0}{r.LatencyMicroseconds[^1] / 1000,9:N1}{r.Unproven,10}");
    }
}
