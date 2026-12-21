using System.Globalization;
using System.Xml.Linq;
using Safeguarding.Application.Files;
using Safeguarding.Domain;

namespace Safeguarding.Cli.Simulation;

/// <summary>Writes the part of a camt.053 statement that the reader uses. Only the simulated bank needs this.</summary>
public static class Camt053Writer
{
    private static readonly XNamespace Ns = "urn:iso:std:iso:20022:tech:xsd:camt.053.001.08";

    public static byte[] Write(Statement statement)
    {
        var document = new XDocument(new XElement(Ns + "Document", new XElement(Ns + "BkToCstmrStmt",
            new XElement(Ns + "GrpHdr", new XElement(Ns + "MsgId", statement.Id)),
            new XElement(Ns + "Stmt",
                new XElement(Ns + "Id", statement.Id),
                new XElement(Ns + "Acct", new XElement(Ns + "Id", new XElement(Ns + "Othr",
                    new XElement(Ns + "Id", statement.Account)))),
                Balance("OPBD", statement.Opening, statement.Day),
                Balance("CLBD", statement.Closing, statement.Day),
                statement.Lines.Select(Entry)))));
        using var stream = new MemoryStream();
        document.Save(stream);
        return stream.ToArray();
    }

    private static XElement Balance(string code, long pence, DateOnly day) => new(Ns + "Bal",
        new XElement(Ns + "Tp", new XElement(Ns + "CdOrPrtry", new XElement(Ns + "Cd", code))),
        Amount(pence), Marker(pence), Date("Dt", day));

    private static XElement Entry(StatementLine line) => new(Ns + "Ntry",
        Amount(line.Pence), Marker(line.Pence),
        new XElement(Ns + "Sts", new XElement(Ns + "Cd", "BOOK")),
        Date("BookgDt", line.Day),
        new XElement(Ns + "AcctSvcrRef", line.BankRef),
        new XElement(Ns + "BkTxCd", new XElement(Ns + "Prtry", new XElement(Ns + "Cd", line.Scheme switch
        {
            Scheme.FasterPayments => "FPS",
            Scheme.Chaps => "CHAPS",
            Scheme.Bacs => "BACS",
            _ => "CARD",
        }))),
        new XElement(Ns + "NtryDtls", new XElement(Ns + "TxDtls",
            new XElement(Ns + "Refs", new XElement(Ns + "EndToEndId",
                line.Reference.Length == 0 ? "NOTPROVIDED" : line.Reference)),
            new XElement(Ns + "RmtInf", new XElement(Ns + "Ustrd", line.Narrative)))));

    private static XElement Amount(long pence) => new(Ns + "Amt", new XAttribute("Ccy", "GBP"),
        (Math.Abs(pence) / 100m).ToString("0.00", CultureInfo.InvariantCulture));

    private static XElement Marker(long pence) => new(Ns + "CdtDbtInd", pence < 0 ? "DBIT" : "CRDT");

    private static XElement Date(string name, DateOnly day) => new(Ns + name,
        new XElement(Ns + "Dt", day.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture)));
}
