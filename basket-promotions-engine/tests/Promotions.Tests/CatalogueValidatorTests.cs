using System.Text.Json;
using Promotions.Api;
using Promotions.Core.Catalogues;
using Promotions.Core.Domain;
using static Promotions.Tests.Make;

namespace Promotions.Tests;

public class CatalogueValidatorTests
{
    public static TheoryData<string, string> BadOffers() => new()
    {
        { """{"kind":"multiBuy","id":"B","name":"B","pool":{"tags":["a"]},"quantity":1,"pricePence":100}""", "quantity" },
        { """{"kind":"multiBuy","id":"B","name":"B","pool":{"tags":["zzz"]},"quantity":2,"pricePence":100}""", "matches nothing" },
        { """{"kind":"multiBuy","id":"B","name":"B","pool":{},"quantity":2,"pricePence":100}""", "selects nothing" },
        { """{"kind":"cheapestDiscounted","id":"B","name":"B","pool":{"tags":["a"]},"quantity":3,"percentOff":120}""", "percentage" },
        { """{"kind":"mealDeal","id":"B","name":"B","slots":[{"tags":["a"]}],"pricePence":100}""", "2 to 5 parts" },
        { """{"kind":"reducedPrice","id":"B","name":"B","pool":{"tags":["a"]}}""", "either a percentage or a price" },
        { """{"kind":"spendAndSave","id":"B","name":"B","minimumSpendPence":100,"savePence":100}""", "less than the minimum" },
        { """{"kind":"basketPercent","id":"B","name":"B","percentOff":10,"starts":"2026-02-01","ends":"2026-01-01"}""", "ends before" },
    };

    [Theory]
    [MemberData(nameof(BadOffers))]
    public void Mistakes_are_reported(string offer, string message)
    {
        var parsed = JsonSerializer.Deserialize<Offer>(offer, Json.Options)!;
        var problem = Assert.Single(CatalogueValidator.Validate(new Catalogue([Item("X", 100, "a")], [parsed])));
        Assert.Contains(message, problem, StringComparison.Ordinal);
    }

    [Fact]
    public void Demo_catalogue_is_valid_and_survives_json()
    {
        var catalogue = DemoCatalogue.Create();
        Assert.Empty(CatalogueValidator.Validate(catalogue));
        var copy = JsonSerializer.Deserialize<Catalogue>(JsonSerializer.Serialize(catalogue, Json.Options), Json.Options)!;
        Assert.Equal(catalogue.Offers.Select(o => (o.GetType(), o.Id)), copy.Offers.Select(o => (o.GetType(), o.Id)));
        Assert.Equal(JsonSerializer.Serialize(catalogue, Json.Options), JsonSerializer.Serialize(copy, Json.Options));
    }

    [Fact]
    public void Duplicates_are_reported() =>
        Assert.Equal(2, CatalogueValidator.Validate(new Catalogue(
            [Item("X", 100, "a"), Item("X", 100, "a")], [Any(2, 100), Any(2, 100)])).Count);
}
