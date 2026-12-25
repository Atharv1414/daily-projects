using System.Globalization;
using System.Text.Json;
using Microsoft.Data.Sqlite;
using Promotions.Core.Domain;
using Promotions.Core.Returns;

namespace Promotions.Api.Persistence;

public sealed record StoredReceipt(
    string Id,
    int CatalogueVersion,
    string SoldAt,
    Basket Basket,
    PricedBasket Receipt,
    long RefundedPence,
    IReadOnlyList<int> ReturnedPositions,
    string RequestHash);

public sealed record NewReceipt(
    string Till,
    string IdempotencyKey,
    string RequestHash,
    int CatalogueVersion,
    Basket Basket,
    PricedBasket Receipt);

/// <summary>Sales and returns.</summary>
public sealed class ReceiptStore(Database database, TimeProvider clock)
{
    /// <summary>
    /// Saves a sale, or hands back the one already saved under the same key. The unique index decides, so two copies of
    /// a retried request cannot both be written.
    /// </summary>
    public (StoredReceipt Receipt, bool Created) Save(NewReceipt sale)
    {
        ArgumentNullException.ThrowIfNull(sale);
        using var connection = database.Open();
        using var command = connection.CreateCommand();
        command.CommandText = """
            INSERT INTO receipts
                (id, till, idempotency_key, request_hash, catalogue_version, sold_at, basket, receipt, total_pence)
            VALUES ($id, $till, $key, $hash, $version, $at, $basket, $receipt, $total)
            ON CONFLICT (till, idempotency_key) DO NOTHING
            """;
        command.Parameters.AddWithValue("$id", $"R-{Guid.CreateVersion7():N}");
        command.Parameters.AddWithValue("$till", sale.Till);
        command.Parameters.AddWithValue("$key", sale.IdempotencyKey);
        command.Parameters.AddWithValue("$hash", sale.RequestHash);
        command.Parameters.AddWithValue("$version", sale.CatalogueVersion);
        command.Parameters.AddWithValue("$at", clock.GetUtcNow().ToString("O", CultureInfo.InvariantCulture));
        command.Parameters.AddWithValue("$basket", JsonSerializer.Serialize(sale.Basket, Json.Options));
        command.Parameters.AddWithValue("$receipt", JsonSerializer.Serialize(sale.Receipt, Json.Options));
        command.Parameters.AddWithValue("$total", sale.Receipt.TotalPence);
        var created = command.ExecuteNonQuery() == 1;
        return (FindByKey(connection, sale.Till, sale.IdempotencyKey)!, created);
    }

    public StoredReceipt? FindByKey(string till, string key)
    {
        using var connection = database.Open();
        return FindByKey(connection, till, key);
    }

    public StoredReceipt? Find(string id)
    {
        using var connection = database.Open();
        return Read(connection, null, "id = $a", id);
    }

    public IReadOnlyList<(Basket Basket, long TotalPence)> Recent(int count)
    {
        using var connection = database.Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT basket, total_pence FROM receipts ORDER BY sold_at DESC LIMIT $count";
        command.Parameters.AddWithValue("$count", count);
        using var reader = command.ExecuteReader();
        var rows = new List<(Basket, long)>();
        while (reader.Read())
        {
            rows.Add((JsonSerializer.Deserialize<Basket>(reader.GetString(0), Json.Options)!, reader.GetInt64(1)));
        }

        return rows;
    }

    /// <summary>
    /// Works out and records a refund in one write transaction. The lock is taken before the receipt is read, so two
    /// returns on the same receipt queue up and the second sees the first.
    /// </summary>
    public Refund? Return(string id, IReadOnlySet<int> positions, ReturnReason reason, Func<StoredReceipt, Refund> calculate)
    {
        ArgumentNullException.ThrowIfNull(positions);
        ArgumentNullException.ThrowIfNull(calculate);
        using var connection = database.Open();
        using var transaction = connection.BeginTransaction(deferred: false);
        var receipt = Read(connection, transaction, "id = $a", id);
        if (receipt is null)
        {
            return null;
        }

        var refund = calculate(receipt);
        using var insert = connection.CreateCommand();
        insert.Transaction = transaction;
        insert.CommandText = """
            INSERT INTO returns (receipt_id, returned_at, reason, refund_pence)
            VALUES ($id, $at, $reason, $refund) RETURNING id
            """;
        insert.Parameters.AddWithValue("$id", id);
        insert.Parameters.AddWithValue("$at", clock.GetUtcNow().ToString("O", CultureInfo.InvariantCulture));
        insert.Parameters.AddWithValue("$reason", reason.ToString());
        insert.Parameters.AddWithValue("$refund", refund.RefundPence);
        var returnId = (long)insert.ExecuteScalar()!;
        foreach (var position in positions)
        {
            using var item = connection.CreateCommand();
            item.Transaction = transaction;
            item.CommandText = "INSERT INTO returned_items (receipt_id, position, return_id) VALUES ($id, $position, $return)";
            item.Parameters.AddWithValue("$id", id);
            item.Parameters.AddWithValue("$position", position);
            item.Parameters.AddWithValue("$return", returnId);
            item.ExecuteNonQuery();
        }

        using var update = connection.CreateCommand();
        update.Transaction = transaction;
        update.CommandText = "UPDATE receipts SET refunded_pence = refunded_pence + $refund WHERE id = $id";
        update.Parameters.AddWithValue("$refund", refund.RefundPence);
        update.Parameters.AddWithValue("$id", id);
        update.ExecuteNonQuery();
        transaction.Commit();
        return refund;
    }

    private static StoredReceipt? FindByKey(SqliteConnection connection, string till, string key) =>
        Read(connection, null, "till = $a AND idempotency_key = $b", till, key);

    private static StoredReceipt? Read(
        SqliteConnection connection,
        SqliteTransaction? transaction,
        string where,
        string a,
        string? b = null)
    {
        using var command = connection.CreateCommand();
        command.Transaction = transaction;
#pragma warning disable CA2100 // The filter is one of two constants in this class; values are parameters.
        command.CommandText = $"""
            SELECT id, catalogue_version, sold_at, basket, receipt, refunded_pence, request_hash,
                (SELECT group_concat(position) FROM returned_items WHERE receipt_id = receipts.id)
            FROM receipts WHERE {where}
            """;
#pragma warning restore CA2100
        command.Parameters.AddWithValue("$a", a);
        if (b is not null)
        {
            command.Parameters.AddWithValue("$b", b);
        }

        using var reader = command.ExecuteReader();
        if (!reader.Read())
        {
            return null;
        }

        var returned = reader.IsDBNull(7)
            ? []
            : reader.GetString(7).Split(',').Select(p => int.Parse(p, CultureInfo.InvariantCulture)).Order().ToList();
        return new StoredReceipt(
            reader.GetString(0),
            reader.GetInt32(1),
            reader.GetString(2),
            JsonSerializer.Deserialize<Basket>(reader.GetString(3), Json.Options)!,
            JsonSerializer.Deserialize<PricedBasket>(reader.GetString(4), Json.Options)!,
            reader.GetInt64(5),
            returned,
            reader.GetString(6));
    }
}
