using System.Globalization;
using System.Xml;
using System.Xml.Linq;
using Safeguarding.Domain;

namespace Safeguarding.Application.Files;

public sealed record StatementLine(
    string BankRef, DateOnly Day, Scheme Scheme, long Pence, string Reference, string Narrative);

public sealed record Statement(
    string Id, string Account, DateOnly Day, long Opening, long Closing, IReadOnlyList<StatementLine> Lines);

/// <summary>
/// Reads the ISO 20022 end-of-day statement (camt.053) that UK banks send. A statement is only accepted whole: its
/// opening balance plus its lines must equal its closing balance.
/// </summary>
public static class Camt053Reader
{
    private const string NotProvided = "NOTPROVIDED";

    public static Statement Read(Stream stream)
    {
        var root = Load(stream);
        var ns = root.Name.Namespace;
        if (!ns.NamespaceName.StartsWith("urn:iso:std:iso:20022:tech:xsd:camt.053.", StringComparison.Ordinal))
        {
            throw SafeguardingException.Invalid("This is not a camt.053 statement.");
        }
        var statements = root.Elements(ns + "BkToCstmrStmt").Elements(ns + "Stmt").ToList();
        if (statements is not [var statement])
        {
            throw SafeguardingException.Invalid($"Expected one statement in the file, found {statements.Count}.");
        }

        var id = Text(statement, ns, "Id");
        var account = Text(statement, ns, "Acct", "Id", "Othr", "Id");
        var (opening, _) = Balance(statement, ns, "OPBD");
        var (closing, day) = Balance(statement, ns, "CLBD");
        var lines = statement.Elements(ns + "Ntry")
            .Where(e => Text(e, ns, "Sts", "Cd") == "BOOK") // pending lines are not money yet
            .Select(e => Line(e, ns)).ToList();

        var total = opening + lines.Sum(l => l.Pence);
        if (total != closing)
        {
            throw SafeguardingException.Invalid(string.Create(
                CultureInfo.InvariantCulture,
                $"Statement {id} does not add up: its lines lead to {total / 100m:0.00} but it closes at {closing / 100m:0.00}."));
        }
        return new Statement(id, account, day, opening, closing, lines);
    }

    private static XElement Load(Stream stream)
    {
        // A statement is a file from outside: no DTDs, no external entities, and a ceiling on its size.
        var settings = new XmlReaderSettings
        {
            DtdProcessing = DtdProcessing.Prohibit,
            XmlResolver = null,
            MaxCharactersInDocument = 100_000_000,
        };
        try
        {
            using var reader = XmlReader.Create(stream, settings);
            return XDocument.Load(reader).Root!;
        }
        catch (XmlException e)
        {
            throw SafeguardingException.Invalid($"The statement is not valid XML: {e.Message}");
        }
    }

    private static StatementLine Line(XElement entry, XNamespace ns)
    {
        var details = entry.Element(ns + "NtryDtls")?.Element(ns + "TxDtls");
        var reference = details?.Element(ns + "Refs")?.Element(ns + "EndToEndId")?.Value.Trim() ?? "";
        return new StatementLine(
            Text(entry, ns, "AcctSvcrRef"),
            Date(Text(entry, ns, "BookgDt", "Dt")),
            SchemeOf(Text(entry, ns, "BkTxCd", "Prtry", "Cd")),
            Signed(entry, ns),
            reference == NotProvided ? "" : reference,
            details?.Element(ns + "RmtInf")?.Element(ns + "Ustrd")?.Value.Trim() ?? "");
    }

    private static (long Pence, DateOnly Day) Balance(XElement statement, XNamespace ns, string code)
    {
        var balance = statement.Elements(ns + "Bal")
            .FirstOrDefault(b => b.Element(ns + "Tp")?.Element(ns + "CdOrPrtry")?.Element(ns + "Cd")?.Value == code)
            ?? throw SafeguardingException.Invalid($"The statement has no {code} balance.");
        return (Signed(balance, ns), Date(Text(balance, ns, "Dt", "Dt")));
    }

    private static long Signed(XElement element, XNamespace ns)
    {
        var amount = element.Element(ns + "Amt")
            ?? throw SafeguardingException.Invalid("An amount is missing from the statement.");
        if (amount.Attribute("Ccy")?.Value is not "GBP")
        {
            throw SafeguardingException.Invalid("Only GBP statements are supported.");
        }
        var pence = Amounts.ToPence(amount.Value);
        return Text(element, ns, "CdtDbtInd") switch
        {
            "CRDT" => pence,
            "DBIT" => -pence,
            var other => throw SafeguardingException.Invalid($"Unknown credit or debit marker '{other}'."),
        };
    }

    private static Scheme SchemeOf(string code) => code switch
    {
        "FPS" => Scheme.FasterPayments,
        "CHAPS" => Scheme.Chaps,
        "BACS" => Scheme.Bacs,
        "CARD" => Scheme.Card,
        _ => throw SafeguardingException.Invalid($"Unknown transaction code '{code}'."),
    };

    private static DateOnly Date(string text) =>
        DateOnly.TryParseExact(text, "yyyy-MM-dd", CultureInfo.InvariantCulture, DateTimeStyles.None, out var day)
            ? day
            : throw SafeguardingException.Invalid($"'{text}' is not a date in the form 2026-05-07.");

    private static string Text(XElement element, XNamespace ns, params string[] path)
    {
        var current = element;
        foreach (var name in path)
        {
            current = current.Element(ns + name)
                ?? throw SafeguardingException.Invalid($"The statement is missing {string.Join('/', path)}.");
        }
        return current.Value.Trim();
    }
}

public static class Amounts
{
    /// <summary>Exact pence from text. "12.345" is refused rather than rounded.</summary>
    public static long ToPence(string text)
    {
        if (!decimal.TryParse(
                text, NumberStyles.AllowDecimalPoint | NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out var pounds)
            || Math.Abs(pounds) > 10_000_000_000m)
        {
            throw SafeguardingException.Invalid($"'{text}' is not an amount in pounds.");
        }
        var pence = pounds * 100;
        return pence == decimal.Truncate(pence)
            ? (long)pence
            : throw SafeguardingException.Invalid($"'{text}' has more than two decimal places.");
    }
}
