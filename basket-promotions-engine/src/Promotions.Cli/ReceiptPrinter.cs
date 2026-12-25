using System.Globalization;
using Promotions.Core.Domain;

namespace Promotions.Cli;

internal static class ReceiptPrinter
{
    public static void Print(TextWriter output, string title, PricedBasket basket, bool showProof = true)
    {
        output.WriteLine(title);
        output.WriteLine(new string('-', 64));
        foreach (var unit in basket.Units)
        {
            var bundle = unit.Bundle is { } b ? string.Create(CultureInfo.InvariantCulture, $"[{b}]") : string.Empty;
            output.WriteLine($"{unit.Name,-28}{Money.Format(unit.ShelfPence),9}{Money.Format(unit.PaidPence),12} paid  {bundle}");
        }

        output.WriteLine();
        foreach (var offer in basket.Applied)
        {
            output.WriteLine($"  {offer.Name,-40}{offer.Times,3} x {Money.Format(-offer.SavingPence),10}");
        }

        output.WriteLine($"  {"Total",-40}{Money.Format(basket.TotalPence),16}");
        if (showProof)
        {
            output.WriteLine($"  {(basket.ProvenOptimal ? "Proven cheapest" : $"Within {Money.Format(basket.GapPence)} of the cheapest")}");
        }

        output.WriteLine();
    }
}
