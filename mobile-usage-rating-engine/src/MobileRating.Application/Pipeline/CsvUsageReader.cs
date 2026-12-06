using System.Globalization;
using System.Runtime.CompilerServices;
using MobileRating.Domain;

namespace MobileRating.Application.Pipeline;

/// <summary>A parsed CSV row: either a record or the reason it could not be parsed.</summary>
public sealed record ParsedRow(long Line, UsageEvent? Event, string? Error);

/// <summary>
/// Streams the mediation platform's CDR export. Format (header required):
/// <c>source,event_id,msisdn,type,started_at,quantity,called_number,country</c>.
/// Fields never contain commas, so a plain split is enough; malformed rows are reported, never thrown.
/// </summary>
public static class CsvUsageReader
{
    public const string Header = "source,event_id,msisdn,type,started_at,quantity,called_number,country";

    public static async IAsyncEnumerable<ParsedRow> ReadAsync(TextReader reader, [EnumeratorCancellation] CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(reader);
        var header = await reader.ReadLineAsync(ct);
        if (!string.Equals(header?.Trim(), Header, StringComparison.OrdinalIgnoreCase))
        {
            yield return new ParsedRow(1, null, $"expected header '{Header}'");
            yield break;
        }

        long line = 1;
        while (await reader.ReadLineAsync(ct) is { } text)
        {
            line++;
            if (string.IsNullOrWhiteSpace(text))
            {
                continue;
            }

            yield return Parse(line, text);
        }
    }

    internal static ParsedRow Parse(long line, string text)
    {
        var f = text.Split(',');
        if (f.Length != 8)
        {
            return new ParsedRow(line, null, $"expected 8 fields, found {f.Length}");
        }

        if (!Enum.TryParse<UsageType>(f[3], ignoreCase: true, out var type) || !Enum.IsDefined(type))
        {
            return new ParsedRow(line, null, $"unknown usage type '{f[3]}'");
        }

        if (!DateTimeOffset.TryParse(f[4], CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal, out var started))
        {
            return new ParsedRow(line, null, $"bad timestamp '{f[4]}'");
        }

        if (!long.TryParse(f[5], NumberStyles.Integer, CultureInfo.InvariantCulture, out var quantity))
        {
            return new ParsedRow(line, null, $"bad quantity '{f[5]}'");
        }

        var called = string.IsNullOrWhiteSpace(f[6]) ? null : f[6].Trim();
        return new ParsedRow(line, new UsageEvent(f[0].Trim(), f[1].Trim(), f[2].Trim(), type, started, quantity, called, f[7].Trim().ToUpperInvariant()), null);
    }
}
