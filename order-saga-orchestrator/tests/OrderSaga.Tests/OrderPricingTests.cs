using OrderSaga.Domain;

namespace OrderSaga.Tests;

public class OrderPricingTests
{
    private static readonly Dictionary<string, long> Catalogue = new(StringComparer.Ordinal)
    {
        ["MUG"] = 1_200,
        ["LAMP"] = 12_500,
    };

    [Theory]
    [InlineData("ls14ap", "LS1 4AP")]
    [InlineData("SW1A 1AA", "SW1A 1AA")]
    [InlineData(" g2 1dy ", "G2 1DY")]
    [InlineData("EC1V9LT", "EC1V 9LT")]
    [InlineData("12345", null)]
    [InlineData("LS1", null)]
    [InlineData("", null)]
    public void NormalisePostcode(string raw, string? expected)
    {
        Assert.Equal(expected, OrderPricing.NormalisePostcode(raw));
    }

    [Fact]
    public void Price_UsesCatalogueNotClientAndChargesDeliveryUnderFifty()
    {
        var (order, errors) = OrderPricing.Price(new OrderRequest("c1", [new("MUG", 2)], "LS1 4AP", "tok_1"), Catalogue);
        Assert.Empty(errors);
        Assert.Equal(2_400, order!.SubtotalPence);
        Assert.Equal(395, order.DeliveryPence);
        Assert.Equal(2_795, order.TotalPence);
    }

    [Fact]
    public void Price_FreeDeliveryAtThreshold_AndMergesDuplicateLines()
    {
        var (order, _) = OrderPricing.Price(new OrderRequest("c1", [new("LAMP", 1), new("MUG", 1), new("MUG", 1)], "M1 1AE", "tok_1"), Catalogue);
        Assert.Equal(2, order!.Lines.Count);
        Assert.Equal(0, order.DeliveryPence);
    }

    [Fact]
    public void Price_ReportsEveryProblem()
    {
        var request = new OrderRequest("", [new("NOPE", 1), new("MUG", 11)], "not a postcode", "4111111111111111");
        var (order, errors) = OrderPricing.Price(request, Catalogue);
        Assert.Null(order);
        Assert.Contains("customerId", errors.Keys);
        Assert.Contains("deliveryPostcode", errors.Keys);
        Assert.Contains("paymentToken", errors.Keys);
        Assert.Contains("lines[NOPE]", errors.Keys);
        Assert.Contains("lines[MUG]", errors.Keys);
    }

    [Fact]
    public void Price_RejectsEmptyBasket()
    {
        var (_, errors) = OrderPricing.Price(new OrderRequest("c1", [], "LS1 4AP", "tok_1"), Catalogue);
        Assert.Contains("lines", errors.Keys);
    }

    [Theory]
    [InlineData("BT1 5GS", "BT")]
    [InlineData("G2 1DY", "G")]
    [InlineData("KW15 1HR", "KW")]
    public void Area_IsTheLeadingLetters(string postcode, string area)
    {
        Assert.Equal(area, OrderPricing.Area(postcode));
    }
}
