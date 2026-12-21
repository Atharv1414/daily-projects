using System.Globalization;
using System.Text;
using Safeguarding.Domain;

namespace Safeguarding.Application.Files;

public sealed record CashLine(
    string EntryId, string Account, DateTime BookedAt, Scheme Scheme, long Pence, string Reference, string? Batch);

public sealed record LedgerLine(string EntryId, string Customer, long Pence);

/// <summary>
/// Reads the firm's own two exports. A file with any bad line is refused whole, with every problem listed, because
/// half a cashbook would produce a balance that looks real and is not.
/// </summary>
public static class CsvFiles
{
    public const string CashHeader = "entry_id,account,booked_at,scheme,amount,reference,batch";
    public const string LedgerHeader = "entry_id,customer_id,amount";
    private const int MostProblems = 20;

    public static IReadOnlyList<CashLine> ReadCashbook(Stream stream) => Read(stream, CashHeader, f => new CashLine(
        Required(f[0], "entry_id"),
        Required(f[1], "account"),
        DateTime.TryParseExact(
            f[2], "yyyy-MM-ddTHH:mm:ss", CultureInfo.InvariantCulture, DateTimeStyles.None, out var at)
            ? at
            : throw SafeguardingException.Invalid($"'{f[2]}' is not a time in the form 2026-05-07T09:30:00"),
        Enum.TryParse<Scheme>(f[3], out var scheme) && Enum.IsDefined(scheme) && !char.IsAsciiDigit(f[3][0])
            ? scheme
            : throw SafeguardingException.Invalid($"unknown scheme '{f[3]}'"),
        NotZero(f[4]),
        f[5],
        f[6].Length == 0 ? null : f[6]));

    public static IReadOnlyList<LedgerLine> ReadLedger(Stream stream) => Read(stream, LedgerHeader, f =>
        new LedgerLine(Required(f[0], "entry_id"), Required(f[1], "customer_id"), NotZero(f[2])));

    private static List<T> Read<T>(Stream stream, string header, Func<string[], T> parse)
    {
        using var reader = new StreamReader(stream, Encoding.UTF8, leaveOpen: true);
        if (reader.ReadLine()?.Trim() != header)
        {
            throw SafeguardingException.Invalid($"The first line must be: {header}");
        }
        var columns = header.Count(c => c == ',') + 1;
        var rows = new List<T>();
        var problems = new List<string>();
        var number = 1;
        while (reader.ReadLine() is { } line)
        {
            number++;
            if (line.Length == 0)
            {
                continue;
            }
            try
            {
                var fields = Split(line);
                if (fields.Length != columns)
                {
                    throw SafeguardingException.Invalid($"expected {columns} columns, found {fields.Length}");
                }
                rows.Add(parse(fields));
            }
            catch (SafeguardingException e)
            {
                problems.Add($"line {number}: {e.Message}");
                if (problems.Count == MostProblems)
                {
                    break;
                }
            }
        }
        return problems.Count == 0
            ? rows
            : throw SafeguardingException.Invalid($"Nothing was imported. {string.Join("; ", problems)}");
    }

    /// <summary>Splits one line, honouring "quoted, fields" and doubled quotes.</summary>
    internal static string[] Split(string line)
    {
        var fields = new List<string>();
        var field = new StringBuilder();
        var quoted = false;
        for (var i = 0; i < line.Length; i++)
        {
            var c = line[i];
            if (quoted)
            {
                if (c != '"')
                {
                    field.Append(c);
                }
                else if (i + 1 < line.Length && line[i + 1] == '"')
                {
                    field.Append('"');
                    i++;
                }
                else
                {
                    quoted = false;
                }
            }
            else if (c == '"' && field.Length == 0)
            {
                quoted = true;
            }
            else if (c == ',')
            {
                fields.Add(field.ToString().Trim());
                field.Clear();
            }
            else
            {
                field.Append(c);
            }
        }
        if (quoted)
        {
            throw SafeguardingException.Invalid("a quote is never closed");
        }
        fields.Add(field.ToString().Trim());
        return [.. fields];
    }

    private static string Required(string value, string name) =>
        value.Length > 0 ? value : throw SafeguardingException.Invalid($"{name} is empty");

    private static long NotZero(string text) =>
        Amounts.ToPence(text) is var pence and not 0 ? pence : throw SafeguardingException.Invalid("the amount is zero");
}
