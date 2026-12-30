using System.Globalization;
using Cgt.Domain;

namespace Cgt.Application;

/// <summary>A file was refused. Nothing in it was loaded, and every bad line is listed at once.</summary>
public sealed class ImportException(IReadOnlyList<string> problems)
    : CgtException($"The file was not loaded. {problems.Count} problem(s): {string.Join("; ", problems.Take(5))}")
{
    public IReadOnlyList<string> Problems { get; } = problems;
}

/// <summary>Turns each broker's own export into the same <see cref="Trade"/>.</summary>
public static class BrokerFormats
{
    private static readonly TimeZoneInfo London = TimeZoneInfo.FindSystemTimeZoneById("Europe/London");

    private static readonly Dictionary<string, Format> Formats = new(StringComparer.Ordinal)
    {
        ["harbourline"] = new(["Trade date", "Reference", "Action", "ISIN", "Units", "Value (GBP)", "Charges (GBP)", "Account"], Harbourline),
        ["northmoor"] = new(["executed_at", "order_id", "side", "isin", "quantity", "price", "currency", "gbp_per_unit", "commission_gbp", "stamp_duty_gbp", "account_type"], Northmoor),
    };

    private delegate Trade LineParser(Func<string, string> column);

    public static IReadOnlyCollection<string> Names => Formats.Keys;

    public static IReadOnlyList<Trade> Parse(string broker, TextReader file)
    {
        if (!Formats.TryGetValue(broker, out var format))
        {
            throw new ImportException([$"'{broker}' is not a known broker. Known: {string.Join(", ", Formats.Keys)}"]);
        }

        using var lines = Csv.Read(file).GetEnumerator();
        if (!lines.MoveNext())
        {
            throw new ImportException(["the file is empty"]);
        }

        // Columns are found by name, because brokers add and move them without warning.
        var header = lines.Current.Fields.Select(f => f.Trim()).ToList();
        var missing = format.Columns.Except(header, StringComparer.OrdinalIgnoreCase).ToList();
        if (missing.Count > 0)
        {
            throw new ImportException([.. missing.Select(m => $"column '{m}' is missing")]);
        }

        var index = format.Columns.ToDictionary(c => c, c => header.FindIndex(h => h.Equals(c, StringComparison.OrdinalIgnoreCase)), StringComparer.Ordinal);
        var trades = new List<Trade>();
        var seen = new HashSet<string>(StringComparer.Ordinal);
        var problems = new List<string>();
        while (lines.MoveNext())
        {
            var (line, fields) = lines.Current;
            try
            {
                if (fields.Length != header.Count)
                {
                    throw new FormatException($"{fields.Length} fields where the header has {header.Count}");
                }

                var trade = format.Parse(name => fields[index[name]].Trim());
                if (trade.Quantity.Sign <= 0)
                {
                    throw new FormatException("the number of shares must be more than zero");
                }

                if (trade.Value < 0 || trade.Costs < 0 || trade.NetAmount < 0)
                {
                    throw new FormatException("amounts cannot be negative");
                }

                if (!seen.Add(trade.Id))
                {
                    throw new FormatException($"reference {trade.Id} appears twice");
                }

                trades.Add(trade with { Id = $"{broker}/{trade.Id}", Account = broker });
            }
            catch (Exception e) when (e is FormatException or CgtException or OverflowException)
            {
                problems.Add($"line {line}: {e.Message}");
            }
        }

        return problems.Count == 0 ? trades : throw new ImportException(problems);
    }

    private static Trade Harbourline(Func<string, string> column) => new(
        Required(column("Reference"), "Reference"),
        string.Empty,
        ParseWrapper(column("Account")),
        ParseKind(column("Action")),
        Isin.Parse(column("ISIN")),
        DateOnly.TryParseExact(column("Trade date"), "dd/MM/yyyy", CultureInfo.InvariantCulture, DateTimeStyles.None, out var date)
            ? date
            : throw new FormatException($"'{column("Trade date")}' is not a date like 31/01/2025"),
        Quantity.From(Number(column("Units"))),
        Money(column("Value (GBP)")),
        Money(column("Charges (GBP)")));

    private static Trade Northmoor(Func<string, string> column)
    {
        // Times arrive in UTC. A trade at 23:30Z on 5 April happened at half past midnight on 6 April in London: the next tax year.
        if (!DateTimeOffset.TryParseExact(column("executed_at"), "yyyy-MM-dd'T'HH:mm:ssK", CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal, out var instant))
        {
            throw new FormatException($"'{column("executed_at")}' is not a time like 2025-01-31T14:05:00Z");
        }

        var quantity = Quantity.From(Number(column("quantity")));
        var price = Number(column("price"));
        var rate = column("currency") switch
        {
            "GBP" => 1m,
            "GBX" => 0.01m, // London prices are quoted in pence. Reading 412.50 as pounds is the classic mistake.
            "" => throw new FormatException("the currency is missing"),
            var other => Number(column("gbp_per_unit")) is > 0m and var fx ? fx : throw new FormatException($"{other} needs an exchange rate"),
        };
        return new Trade(
            Required(column("order_id"), "order_id"),
            string.Empty,
            ParseWrapper(column("account_type")),
            ParseKind(column("side")),
            Isin.Parse(column("isin")),
            DateOnly.FromDateTime(TimeZoneInfo.ConvertTime(instant, London).DateTime),
            quantity,
            quantity.Times(price * rate),
            Money(column("commission_gbp")) + Money(column("stamp_duty_gbp")));
    }

    private static string Required(string text, string name) => text.Length > 0 ? text : throw new FormatException($"{name} is missing");

    private static TradeKind ParseKind(string text) => text.ToUpperInvariant() switch
    {
        "BUY" or "BOUGHT" => TradeKind.Buy,
        "SELL" or "SOLD" => TradeKind.Sell,
        "RIGHTS" => TradeKind.Rights,
        _ => throw new FormatException($"'{text}' is not a kind of trade this understands"),
    };

    private static Wrapper ParseWrapper(string text) => text.ToUpperInvariant() switch
    {
        "GIA" or "GENERAL" => Wrapper.General,
        "ISA" => Wrapper.Isa,
        "SIPP" or "PENSION" => Wrapper.Pension,
        _ => throw new FormatException($"'{text}' is not a known kind of account"),
    };

    private static decimal Number(string text) =>
        decimal.TryParse(text, NumberStyles.AllowDecimalPoint | NumberStyles.AllowThousands | NumberStyles.AllowLeadingSign, CultureInfo.InvariantCulture, out var number)
            ? number
            : throw new FormatException($"'{text}' is not a number");

    private static decimal Money(string text)
    {
        var amount = text.Length == 0 ? 0m : Number(text);
        return decimal.Round(amount, 2) == amount ? amount : throw new FormatException($"'{text}' has fractions of a penny");
    }

    private sealed record Format(string[] Columns, LineParser Parse);
}
