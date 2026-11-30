using Microsoft.Data.Sqlite;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Application.Projections;

/// <summary>The claims team's register: every claim with its peril, reserve and payment.</summary>
public sealed class ClaimsRegisterProjection : IProjection
{
    public string Name => "claims-register";

    public async Task ApplyAsync(StoredEvent stored, IPolicyEvent domainEvent, SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(stored);
        SqliteCommand? command = domainEvent switch
        {
            ClaimNotified e => connection.Command(
                "INSERT OR IGNORE INTO claims_register (claim_id, stream_id, policy_number, peril, loss_date, status, reserve_pence, notified_at) VALUES ($c, $s, $n, $per, $l, 'Open', $r, $t)", tx)
                .With("$c", e.ClaimId).With("$s", stored.StreamId).With("$n", e.ClaimId[..e.ClaimId.LastIndexOf("-C", StringComparison.Ordinal)])
                .With("$per", e.Peril.ToString()).With("$l", e.LossDate.ToString("O", System.Globalization.CultureInfo.InvariantCulture)).With("$r", e.Reserve.Pence).With("$t", Iso.Write(e.NotifiedAt)),
            ClaimSettled e => connection.Command(
                "UPDATE claims_register SET status = 'Settled', reserve_pence = 0, paid_pence = $paid, closed_at = $t WHERE claim_id = $c", tx)
                .With("$c", e.ClaimId).With("$paid", e.Paid.Pence).With("$t", Iso.Write(e.SettledAt)),
            ClaimWithdrawn e => connection.Command(
                "UPDATE claims_register SET status = 'Withdrawn', reserve_pence = 0, closed_at = $t WHERE claim_id = $c", tx)
                .With("$c", e.ClaimId).With("$t", Iso.Write(e.WithdrawnAt)),
            _ => null,
        };
        if (command is null)
        {
            return;
        }

        await using (command)
        {
            await command.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
        }
    }

    public async Task ResetAsync(SqliteConnection connection, SqliteTransaction tx, CancellationToken ct)
    {
        await using var command = connection.Command("DELETE FROM claims_register", tx);
        await command.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
    }
}
