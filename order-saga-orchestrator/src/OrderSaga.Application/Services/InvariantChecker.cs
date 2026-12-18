using System.Globalization;
using OrderSaga.Application.Persistence;

namespace OrderSaga.Application.Services;

public sealed record InvariantReport(int SagasChecked, IReadOnlyList<string> Violations)
{
    public bool Holds => Violations.Count == 0;
}

/// <summary>
/// Audits the whole database against what a finished saga promises, by SQL across the orchestrator's and the
/// participants' tables. This is the test oracle for chaos runs: the answer must be zero violations, every time.
/// </summary>
public static class InvariantChecker
{
    private static readonly (string Name, string Sql)[] Checks =
    [
        ("completed order without exactly one captured payment of the order total", """
            SELECT s.id FROM sagas s
            WHERE s.status = 'Completed'
              AND (SELECT COUNT(*) FROM payments p WHERE p.saga_id = s.id AND p.status = 'Captured' AND p.amount_pence = s.total_pence) <> 1
            """),
        ("completed order without a booked shipment", """
            SELECT s.id FROM sagas s
            WHERE s.status = 'Completed' AND NOT EXISTS (SELECT 1 FROM shipments h WHERE h.saga_id = s.id AND h.status = 'Booked')
            """),
        ("completed order with stock still held or released", """
            SELECT DISTINCT s.id FROM sagas s JOIN reservations r ON r.saga_id = s.id
            WHERE s.status = 'Completed' AND r.status <> 'Committed'
            """),
        ("completed order not confirmed by exactly one email", """
            SELECT s.id FROM sagas s
            WHERE s.status = 'Completed' AND (SELECT COUNT(*) FROM emails e WHERE e.saga_id = s.id) <> 1
            """),
        ("compensated order with money taken or a live authorisation", """
            SELECT DISTINCT s.id FROM sagas s JOIN payments p ON p.saga_id = s.id
            WHERE s.status = 'Compensated' AND p.status <> 'Voided'
            """),
        ("compensated order with a live shipment", """
            SELECT DISTINCT s.id FROM sagas s JOIN shipments h ON h.saga_id = s.id
            WHERE s.status = 'Compensated' AND h.status <> 'Cancelled'
            """),
        ("compensated order still holding or consuming stock", """
            SELECT DISTINCT s.id FROM sagas s JOIN reservations r ON r.saga_id = s.id
            WHERE s.status = 'Compensated' AND r.status <> 'Released'
            """),
        ("stock row disagrees with its reservations", """
            SELECT k.sku FROM stock k
            WHERE k.reserved <> (SELECT COALESCE(SUM(quantity), 0) FROM reservations r WHERE r.sku = k.sku AND r.status = 'Held')
               OR k.on_hand <> k.opening - (SELECT COALESCE(SUM(quantity), 0) FROM reservations r WHERE r.sku = k.sku AND r.status = 'Committed')
            """),
        ("saga applied the same step twice", """
            SELECT saga_id FROM payments GROUP BY saga_id HAVING COUNT(*) > 1
            UNION ALL SELECT saga_id FROM shipments GROUP BY saga_id HAVING COUNT(*) > 1
            UNION ALL SELECT saga_id FROM (SELECT saga_id, sku FROM reservations GROUP BY saga_id, sku HAVING COUNT(*) > 1)
            """),
    ];

    public static async Task<InvariantReport> CheckAsync(Database database, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(database);
        await using var connection = await database.OpenAsync(ct);
        var violations = new List<string>();
        foreach (var (name, sql) in Checks)
        {
            await using var cmd = connection.CreateCommand();
            cmd.CommandText = sql;
            await using var reader = await cmd.ExecuteReaderAsync(ct);
            while (await reader.ReadAsync(ct))
            {
                violations.Add($"{name}: {reader.GetString(0)}");
            }
        }

        await using var count = connection.CreateCommand();
        count.CommandText = "SELECT COUNT(*) FROM sagas WHERE status IN ('Completed', 'Compensated')";
        var checkedCount = Convert.ToInt32(await count.ExecuteScalarAsync(ct), CultureInfo.InvariantCulture);
        return new InvariantReport(checkedCount, violations);
    }
}
