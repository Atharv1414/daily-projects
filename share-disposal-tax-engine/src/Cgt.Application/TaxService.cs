using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Cgt.Domain;

namespace Cgt.Application;

public sealed record ImportResult(int Loaded, int AlreadyLoaded);

/// <summary>One sale as it was reported, small enough to keep and to compare later.</summary>
public sealed record FiledSale(string Security, DateOnly Date, decimal Shares, decimal Proceeds, decimal Cost, decimal Gain, string MatchedWith);

public sealed record FiledYear(string TaxYear, decimal Net, decimal TaxableGain, decimal TaxLowest, decimal TaxHighest, decimal LossesCarriedForward, IReadOnlyList<FiledSale> Sales);

public sealed record SaleChange(string Security, DateOnly Date, decimal? GainFiled, decimal? GainNow, string? MatchedWithFiled, string? MatchedWithNow);

/// <summary>What moved since the figures were filed. A 30-day purchase after 5 April can change a year that has already closed.</summary>
public sealed record AmendmentReport(int FiledVersion, DateOnly FiledAsAt, bool HasChanged, decimal NetFiled, decimal NetNow, decimal TaxFiled, decimal TaxNow, IReadOnlyList<SaleChange> Changes);

public sealed class TaxService(SqliteStore store)
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    public ImportResult Import(string investor, string broker, TextReader file)
    {
        var trades = BrokerFormats.Parse(broker, file);

        // Brokers are loaded one at a time, so a shortfall may only mean the other broker's file is still to come.
        // The check here is that the file itself can be stored; Statement reports shortfalls.
        var loaded = store.AddTrades(investor, trades, static _ => { });
        return new ImportResult(loaded, trades.Count - loaded);
    }

    public Statement Statement(Investor investor, DateOnly? asAt = null)
    {
        var ledger = store.Ledger(investor.Id);
        return Domain.Statement.For(asAt is { } day ? ledger.AsAt(day) : ledger, store.Incomes(investor.Id), null, investor.LossesBroughtForward);
    }

    public (FiledVersion Filed, bool IsNew) File(Investor investor, TaxYear year, DateOnly asAt)
    {
        var body = JsonSerializer.Serialize(Summarise(investor, year, asAt), Json);
        return store.File(investor.Id, year, asAt, Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(body))), body);
    }

    public AmendmentReport? CompareWithFiled(Investor investor, TaxYear year, DateOnly asAt)
    {
        if (store.LatestFiled(investor.Id, year) is not { } filed)
        {
            return null;
        }

        var then = JsonSerializer.Deserialize<FiledYear>(filed.Body, Json)!;
        var now = Summarise(investor, year, asAt);
        var old = then.Sales.ToDictionary(s => (s.Security, s.Date));
        var current = now.Sales.ToDictionary(s => (s.Security, s.Date));
        var changes = old.Keys.Union(current.Keys)
            .OrderBy(k => k.Date).ThenBy(k => k.Security, StringComparer.Ordinal)
            .Select(k => (Key: k, Then: old.GetValueOrDefault(k), Now: current.GetValueOrDefault(k)))
            .Where(x => x.Then != x.Now)
            .Select(x => new SaleChange(x.Key.Security, x.Key.Date, x.Then?.Gain, x.Now?.Gain, x.Then?.MatchedWith, x.Now?.MatchedWith))
            .ToList();
        return new AmendmentReport(
            filed.Version,
            filed.AsAt,
            changes.Count > 0 || then.TaxHighest != now.TaxHighest || then.TaxLowest != now.TaxLowest,
            then.Net,
            now.Net,
            then.TaxHighest,
            now.TaxHighest,
            changes);
    }

    private FiledYear Summarise(Investor investor, TaxYear year, DateOnly asAt)
    {
        var result = Statement(investor, asAt).Year(year);
        return new FiledYear(
            year.ToString(),
            result?.Net ?? 0m,
            result?.TaxableGain ?? 0m,
            result?.Tax.Lowest ?? 0m,
            result?.Tax.Highest ?? 0m,
            result?.LossesCarriedForward ?? investor.LossesBroughtForward,
            [.. (result?.Disposals ?? []).Select(d => new FiledSale(d.Security, d.Date, d.Quantity.ToDecimal(), d.Proceeds, d.Cost, d.Gain, Describe(d)))]);
    }

    private static string Describe(Disposal disposal) => string.Join(" + ", disposal.Parts.Select(p => p.Rule switch
    {
        MatchRule.SameDay => $"{p.Quantity} bought the same day",
        MatchRule.ThirtyDay => string.Create(CultureInfo.InvariantCulture, $"{p.Quantity} bought {p.AcquiredOn:yyyy-MM-dd}"),
        _ => $"{p.Quantity} from the pool",
    }));
}
