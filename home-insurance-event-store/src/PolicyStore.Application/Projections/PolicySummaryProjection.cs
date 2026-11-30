using Microsoft.Data.Sqlite;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Application.Projections;

/// <summary>One row per policy for search and lists: the "current state" table most screens need.</summary>
public sealed class PolicySummaryProjection : IProjection
{
    public string Name => "policy-summary";

    public async Task ApplyAsync(StoredEvent stored, IPolicyEvent domainEvent, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(stored);
        var (sql, args) = domainEvent switch
        {
            QuoteIssued e => (
                """
                INSERT INTO policy_summary (stream_id, quote_reference, holder_name, postcode, postcode_area, status, annual_gross_pence, version, last_position)
                VALUES ($s, $q, $h, $pc, $pa, 'Quoted', $g, $v, $p)
                """,
                new Dictionary<string, object?> { ["$q"] = e.QuoteReference, ["$h"] = e.Holder.Name, ["$pc"] = e.Risk.Postcode, ["$pa"] = e.Risk.PostcodeArea, ["$g"] = e.Premium.Gross.Pence }),
            QuoteDeclined e => (
                """
                INSERT INTO policy_summary (stream_id, quote_reference, holder_name, postcode, postcode_area, status, annual_gross_pence, version, last_position)
                VALUES ($s, $q, $h, $pc, $pa, 'Declined', 0, $v, $p)
                """,
                new Dictionary<string, object?> { ["$q"] = e.QuoteReference, ["$h"] = e.Holder.Name, ["$pc"] = e.Risk.Postcode, ["$pa"] = e.Risk.PostcodeArea }),
            PolicyBound e => (
                "UPDATE policy_summary SET policy_number = $n, status = 'Live', term = 1, inception = $i, expiry = $x, version = $v, last_position = $p WHERE stream_id = $s",
                new Dictionary<string, object?> { ["$n"] = e.PolicyNumber, ["$i"] = e.Inception.ToString("O", System.Globalization.CultureInfo.InvariantCulture), ["$x"] = e.Expiry.ToString("O", System.Globalization.CultureInfo.InvariantCulture) }),
            CoverAdjusted e => (
                "UPDATE policy_summary SET annual_gross_pence = $g, postcode = $pc, postcode_area = $pa, version = $v, last_position = $p WHERE stream_id = $s",
                new Dictionary<string, object?> { ["$g"] = e.NewAnnualPremium.Gross.Pence, ["$pc"] = e.Risk.Postcode, ["$pa"] = e.Risk.PostcodeArea }),
            ClaimNotified => (
                "UPDATE policy_summary SET open_claims = open_claims + 1, version = $v, last_position = $p WHERE stream_id = $s",
                []),
            ClaimSettled e => (
                "UPDATE policy_summary SET open_claims = open_claims - 1, paid_claims_pence = paid_claims_pence + $paid, version = $v, last_position = $p WHERE stream_id = $s",
                new Dictionary<string, object?> { ["$paid"] = e.Paid.Pence }),
            ClaimWithdrawn => (
                "UPDATE policy_summary SET open_claims = open_claims - 1, version = $v, last_position = $p WHERE stream_id = $s",
                []),
            PolicyCancelled => (
                "UPDATE policy_summary SET status = 'Cancelled', version = $v, last_position = $p WHERE stream_id = $s",
                []),
            PolicyRenewed e => (
                "UPDATE policy_summary SET term = $t, inception = $i, expiry = $x, annual_gross_pence = $g, version = $v, last_position = $p WHERE stream_id = $s",
                new Dictionary<string, object?> { ["$t"] = e.Term, ["$i"] = e.Inception.ToString("O", System.Globalization.CultureInfo.InvariantCulture), ["$x"] = e.Expiry.ToString("O", System.Globalization.CultureInfo.InvariantCulture), ["$g"] = e.Premium.Gross.Pence }),
            _ => (null, []),
        };
        if (sql is null)
        {
            return;
        }

        await using var command = connection.Command(sql, tx).With("$s", stored.StreamId).With("$v", stored.Version).With("$p", stored.Position);
        foreach (var (name, value) in args)
        {
            command.With(name, value);
        }

        await command.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }

    public async Task ResetAsync(SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        await using var command = connection.Command("DELETE FROM policy_summary", tx);
        await command.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }
}
