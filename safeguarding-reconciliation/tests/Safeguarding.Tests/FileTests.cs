using System.Text;
using Safeguarding.Application;
using Safeguarding.Application.Files;
using Safeguarding.Cli.Simulation;
using Safeguarding.Domain;

namespace Safeguarding.Tests;

public sealed class FileTests
{
    private static readonly DateOnly Day = new(2026, 9, 21);

    private static Statement Sample => new("S1", "SG", Day, 1_000, 1_449,
        [new("B1", Day, Scheme.FasterPayments, 500, "R1", "in"), new("B2", Day, Scheme.Bacs, -51, "", "out")]);

    private static MemoryStream Text(string text) => new(Encoding.UTF8.GetBytes(text));

    private static string Xml(Statement statement) => Encoding.UTF8.GetString(Camt053Writer.Write(statement));

    [Fact]
    public void A_statement_survives_the_round_trip()
    {
        var read = Camt053Reader.Read(new MemoryStream(Camt053Writer.Write(Sample)));
        Assert.Equal(Sample.Lines, read.Lines);
        Assert.Equal((Sample.Id, Sample.Opening, Sample.Closing, Sample.Day), (read.Id, read.Opening, read.Closing, read.Day));
    }

    [Fact]
    public void A_statement_that_does_not_add_up_is_refused()
    {
        var error = Assert.Throws<SafeguardingException>(
            () => Camt053Reader.Read(new MemoryStream(Camt053Writer.Write(Sample with { Closing = 1_450 }))));
        Assert.Contains("does not add up", error.Message, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData("camt.053.001.08", "camt.052.001.08", "not a camt.053")]
    [InlineData("Ccy=\"GBP\"", "Ccy=\"EUR\"", "Only GBP")]
    [InlineData("OPBD", "ITBD", "no OPBD")]
    [InlineData(">FPS<", ">XYZ<", "Unknown transaction code")]
    [InlineData("</Document>", "", "not valid XML")]
    public void Unusable_statements_are_refused_with_a_reason(string find, string replace, string reason)
    {
        var error = Assert.Throws<SafeguardingException>(
            () => Camt053Reader.Read(Text(Xml(Sample).Replace(find, replace, StringComparison.Ordinal))));
        Assert.Contains(reason, error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Pending_lines_are_not_money_yet()
    {
        var xml = Xml(Sample with { Closing = 1_500 });
        var last = xml.LastIndexOf("BOOK", StringComparison.Ordinal);
        Assert.Single(Camt053Reader.Read(Text(xml[..last] + "PDNG" + xml[(last + 4)..])).Lines);
    }

    [Fact]
    public void External_entities_are_refused()
    {
        const string attack = "<!DOCTYPE d [<!ENTITY x SYSTEM \"file:///etc/passwd\">]><Document>&x;</Document>";
        Assert.Throws<SafeguardingException>(() => Camt053Reader.Read(Text(attack)));
    }

    [Theory]
    [InlineData("12.34", 1234)]
    [InlineData("-0.05", -5)]
    [InlineData("7", 700)]
    public void Amounts_are_read_to_the_penny(string text, long pence) => Assert.Equal(pence, Amounts.ToPence(text));

    [Theory]
    [InlineData("12.345")]
    [InlineData("1,000.00")]
    [InlineData("£5")]
    [InlineData("1e3")]
    [InlineData("")]
    public void Doubtful_amounts_are_refused(string text) =>
        Assert.Throws<SafeguardingException>(() => Amounts.ToPence(text));

    [Fact]
    public void A_cashbook_with_bad_lines_reports_every_one()
    {
        var error = Assert.Throws<SafeguardingException>(() => CsvFiles.ReadCashbook(Text(
            $"{CsvFiles.CashHeader}\nE1,SG,2026-09-21T09:00:00,Card,5.00,,\nE2,SG,yesterday,Card,5.00,,\nE3,SG,2026-09-21T09:00:00,3,5.00,,\nE4,SG")));
        Assert.Contains("line 3", error.Message, StringComparison.Ordinal);
        Assert.Contains("line 4: unknown scheme", error.Message, StringComparison.Ordinal);
        Assert.Contains("line 5: expected 7 columns", error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void Quoted_fields_can_hold_commas_and_quotes()
    {
        Assert.Equal(["a", "b, \"c\"", ""], CsvFiles.Split("a,\"b, \"\"c\"\"\","));
        Assert.Throws<SafeguardingException>(() => CsvFiles.Split("a,\"b"));
    }
}
