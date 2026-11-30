using Microsoft.Data.Sqlite;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Application.Projections;

/// <summary>
/// The finance view: one row per money movement, booked to the month it takes effect. Keyed by global
/// position, so applying the same event twice is a no-op (INSERT OR IGNORE) even without the checkpoint.
/// </summary>
public sealed class PremiumLedgerProjection : IProjection
{
    public string Name => "premium-ledger";

    public async Task ApplyAsync(StoredEvent stored, IPolicyEvent domainEvent, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(stored);
        if (domainEvent is QuoteIssued quote)
        {
            await RememberQuoteAsync(connection, tx, stored.StreamId, quote.Premium, ct).ConfigureAwait(false);
            return;
        }

        (string Kind, DateOnly Effective, Money Gross, Money Ipt, string? Number)? row = domainEvent switch
        {
            PolicyBound e => ("new-business", e.Inception, Money.Zero, Money.Zero, e.PolicyNumber),
            CoverAdjusted { ChargeWaived: false } e => ("adjustment", e.EffectiveDate, e.Charge, e.ChargeIpt, null),
            PolicyCancelled e => ("cancellation", e.EffectiveDate, -e.Refund, -e.Refund.Times(RateTable.IptRate / (1 + RateTable.IptRate)), null),
            PolicyRenewed e => ("renewal", e.Inception, e.Premium.Gross, e.Premium.Ipt, null),
            _ => null,
        };
        if (row is null)
        {
            return;
        }

        var (kind, effective, gross, ipt, number) = row.Value;
        if (domainEvent is PolicyBound)
        {
            // The bound event carries no premium; it is the one on the latest quote, which this projection remembers.
            (gross, ipt) = await QuotedPremiumAsync(connection, tx, stored.StreamId, ct).ConfigureAwait(false);
        }
        else
        {
            number = await PolicyNumberAsync(connection, tx, stored.StreamId, ct).ConfigureAwait(false);
        }

        await using var insert = connection.Command(
            "INSERT OR IGNORE INTO premium_transactions VALUES ($p, $s, $n, $k, $m, $g, $i)", tx)
            .With("$p", stored.Position).With("$s", stored.StreamId).With("$n", number).With("$k", kind)
            .With("$m", effective.ToString("yyyy-MM", System.Globalization.CultureInfo.InvariantCulture)).With("$g", gross.Pence).With("$i", ipt.Pence);
        await insert.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }

    public async Task ResetAsync(SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        await using var command = connection.Command("DELETE FROM premium_transactions; DELETE FROM ledger_quotes;", tx);
        await command.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }

    /// <summary>Quotes are remembered in a private table so binding can book the quoted premium.</summary>
    private static async Task RememberQuoteAsync(SqliteConnection connection, SqliteTransaction tx, string streamId, PremiumBreakdown premium, CancellationToken ct)
    {
        await using var upsert = connection.Command(
            "INSERT OR REPLACE INTO ledger_quotes VALUES ($s, $g, $i)", tx).With("$s", streamId).With("$g", premium.Gross.Pence).With("$i", premium.Ipt.Pence);
        await upsert.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }

    private static async Task<(Money, Money)> QuotedPremiumAsync(SqliteConnection connection, SqliteTransaction tx, string streamId, CancellationToken ct)
    {
        await using var query = connection.Command("SELECT gross_pence, ipt_pence FROM ledger_quotes WHERE stream_id = $s", tx).With("$s", streamId);
        await using var reader = await query.ExecuteReaderAsync(ct).ConfigureAwait(false);
        return await reader.ReadAsync(ct).ConfigureAwait(false)
            ? (new Money(reader.GetInt64(0)), new Money(reader.GetInt64(1)))
            : throw new InvalidOperationException($"No quote seen for {streamId} before it was bound.");
    }

    private static async Task<string> PolicyNumberAsync(SqliteConnection connection, SqliteTransaction tx, string streamId, CancellationToken ct)
    {
        await using var query = connection.Command(
            "SELECT policy_number FROM premium_transactions WHERE stream_id = $s AND kind = 'new-business'", tx).With("$s", streamId);
        return (string?)await query.ExecuteScalarAsync(ct).ConfigureAwait(false)
            ?? throw new InvalidOperationException($"No new-business row for {streamId}.");
    }
}
