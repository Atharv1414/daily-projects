using Cgt.Application;
using Cgt.Domain;

namespace Cgt.Tests;

public sealed class ImportTests
{
    private const string HarbourlineHeader = "Trade date,Reference,Action,ISIN,Units,Value (GBP),Charges (GBP),Account\n";
    private const string NorthmoorHeader = "executed_at,order_id,side,isin,quantity,price,currency,gbp_per_unit,commission_gbp,stamp_duty_gbp,account_type\n";

    [Fact]
    public void Harbourline_ReadsQuotedThousandsAndUkDates()
    {
        var trade = Assert.Single(Harbourline("05/04/2025,H-1,Bought,GB00PENTLA0#,\"4,000.5\",\"5,200.00\",31.95,GIA\r\n"));

        Assert.Equal((new DateOnly(2025, 4, 5), Quantity.From(4000.5m), 5231.95m), (trade.Date, trade.Quantity, trade.NetAmount));
        Assert.Equal("harbourline/H-1", trade.Id);
    }

    [Fact]
    public void Northmoor_PenceAreNotPounds() =>
        Assert.Equal(4125m, Assert.Single(Northmoor("2025-01-31T14:05:00Z,N-1,buy,GB00PENTLA0#,1000,412.50,GBX,,0,0,general")).Value);

    [Theory]
    [InlineData("2025-04-05T23:30:00Z", "2025-26")] // half past midnight on the 6th in London
    [InlineData("2025-04-05T22:59:59Z", "2024-25")]
    [InlineData("2025-01-05T23:30:00Z", "2024-25")]
    public void Northmoor_UsesTheDateInLondon(string time, string year) =>
        Assert.Equal(year, TaxYear.Of(Assert.Single(Northmoor($"{time},N-1,sell,GB00PENTLA0#,10,2,GBP,,0,0,general")).Date).ToString());

    [Fact]
    public void EveryBadLine_IsListed_AndNothingIsLoaded()
    {
        var error = Assert.Throws<ImportException>(() => Harbourline(
            "2025-04-05,H-1,Bought,GB00PENTLA0#,1,1,0,GIA\n" +
            "05/04/2025,H-2,Lent,GB00PENTLA0#,1,1,0,GIA\n" +
            "05/04/2025,H-3,Bought,GB00PENTLB0#,1,1,0,GIA\n" +
            "05/04/2025,H-4,Bought,GB00PENTLA0#,1,1.005,0,GIA\n" +
            "05/04/2025,H-5,Bought,GB00PENTLA0#,1,1,0,GIA\n" +
            "05/04/2025,H-5,Bought,GB00PENTLA0#,1,1,0,GIA\n" +
            "05/04/2025,H-6,Bought,GB00PENTLA0#,-1,1,0,GIA\n" +
            "05/04/2025,H-7,Bought\n"));

        Assert.Equal(["line 2", "line 3", "line 4", "line 5", "line 7", "line 8", "line 9"], error.Problems.Select(p => p[..6]));
        Assert.Contains("mistyped", error.Problems[2], StringComparison.Ordinal);
    }

    [Fact]
    public void AMissingColumn_IsNamed() =>
        Assert.Contains("column 'ISIN' is missing", Assert.Throws<ImportException>(() => BrokerFormats.Parse("harbourline", new StringReader("Trade date,Reference\n"))).Problems);

    [Fact]
    public void AForeignPriceWithoutARate_IsRefused() =>
        Assert.Contains("needs an exchange rate", Assert.Throws<ImportException>(() => Northmoor("2025-01-31T14:05:00Z,N-1,buy,GB00PENTLA0#,1,2,USD,0,0,0,general")).Problems[0], StringComparison.Ordinal);

    [Theory]
    [InlineData("US037833100", 5)] // the example every ISIN guide uses
    [InlineData("GB000263494", 6)]
    public void Isin_CheckDigit(string body, int digit) => Assert.Equal(digit, Isin.CheckDigit(body));

    [Fact]
    public void Csv_HandlesQuotesAndLineBreaks()
    {
        var rows = Csv.Read(new StringReader("a,\"b \"\"c\"\"\",\"d\ne\"\n\nf,,g")).ToList();

        Assert.Equal(["a", "b \"c\"", "d\ne"], rows[0].Fields);
        Assert.Equal((4, 3), (rows[1].Line, rows[1].Fields.Length));
        Assert.Throws<ImportException>(() => Csv.Read(new StringReader("a,\"b")).ToList());
    }

    internal static string Code(string body) => body + Isin.CheckDigit(body);

    private static IReadOnlyList<Trade> Harbourline(string lines) => BrokerFormats.Parse("harbourline", new StringReader(HarbourlineHeader + Fill(lines)));

    private static IReadOnlyList<Trade> Northmoor(string lines) => BrokerFormats.Parse("northmoor", new StringReader(NorthmoorHeader + Fill(lines)));

    // The mistyped code has one wrong letter and keeps the check digit of the right one.
    private static string Fill(string lines)
    {
        var digit = Isin.CheckDigit("GB00PENTLA0").ToString(System.Globalization.CultureInfo.InvariantCulture);
        return lines.Replace("#", digit, StringComparison.Ordinal);
    }
}
