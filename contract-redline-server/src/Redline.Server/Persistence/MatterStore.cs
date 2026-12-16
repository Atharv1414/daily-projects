using System.Globalization;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.Data.Sqlite;
using Redline.Core.Crdt;
using Redline.Core.Review;

namespace Redline.Server.Persistence;

public sealed record Participant(string User, string Party, Role Role);

public sealed record Matter(string Id, string Title, string CreatedBy, DateTimeOffset CreatedAt, IReadOnlyList<Participant> Participants);

public sealed record StoredOp(long Seq, string Author, DateTimeOffset ReceivedAt, string Body, string Hash)
{
    public Op Read() => JsonSerializer.Deserialize<Op>(Body, MatterStore.Json)
        ?? throw new InvalidDataException($"Operation {Seq} is empty.");
}

public sealed record IssuedVersion(int Number, string Label, long ThroughSeq, string Fingerprint, string IssuedBy, DateTimeOffset IssuedAt);

/// <summary>
/// SQLite storage. Each stored operation carries a hash of itself and of the one before it, so a
/// change made behind the server's back breaks the chain from that point on.
/// </summary>
public sealed class MatterStore(Database database)
{
    public const string GenesisHash = "genesis";

    internal static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    {
        Converters = { new JsonStringEnumConverter() },
    };

    public static string Serialise(Op op) => JsonSerializer.Serialize(op, Json);

    public static string HashOf(string previous, string matterId, long seq, string author, DateTimeOffset at, string body)
    {
        // A JSON array, so no choice of author or body can shift the boundary between the fields.
        var content = JsonSerializer.Serialize(new object[] { previous, matterId, seq, author, Stamp(at), body });
        return Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(content)));
    }

    public async Task CreateAsync(Matter matter, StoredOp draft, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var transaction = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        await RunAsync(
            connection, transaction, "INSERT INTO matters (id, title, created_by, created_at) VALUES ($id, $title, $by, $at)", ct,
            ("$id", matter.Id), ("$title", matter.Title), ("$by", matter.CreatedBy), ("$at", Stamp(matter.CreatedAt)));
        foreach (var p in matter.Participants)
        {
            await RunAsync(
                connection, transaction, "INSERT INTO participants (matter_id, user_name, party, role) VALUES ($id, $user, $party, $role)", ct,
                ("$id", matter.Id), ("$user", p.User), ("$party", p.Party), ("$role", p.Role.ToString()));
        }

        await InsertOpAsync(connection, transaction, matter.Id, draft, ct);
        await transaction.CommitAsync(ct);
    }

    public async Task<Matter?> FindAsync(string id, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        var participants = await QueryAsync(
            connection, "SELECT user_name, party, role FROM participants WHERE matter_id = $id ORDER BY party, user_name",
            r => new Participant(r.GetString(0), r.GetString(1), Enum.Parse<Role>(r.GetString(2))), ct, ("$id", id));
        var matters = await QueryAsync(
            connection, "SELECT title, created_by, created_at FROM matters WHERE id = $id",
            r => new Matter(id, r.GetString(0), r.GetString(1), ParseStamp(r.GetString(2)), participants), ct, ("$id", id));
        return matters.SingleOrDefault();
    }

    public async Task<IReadOnlyList<(string Id, string Title, string Party, string Role)>> ListForAsync(string user, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        return await QueryAsync(
            connection,
            """
            SELECT m.id, m.title, p.party, p.role
            FROM participants AS p INNER JOIN matters AS m ON m.id = p.matter_id
            WHERE p.user_name = $user ORDER BY m.created_at DESC, m.id
            """,
            r => (r.GetString(0), r.GetString(1), r.GetString(2), r.GetString(3)), ct, ("$user", user));
    }

    /// <summary>The replica number for a person's device, allocated the first time it connects.</summary>
    public async Task<int> ReplicaForAsync(string matterId, string user, string device, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var transaction = connection.BeginTransaction(deferred: false);
        await RunAsync(
            connection, transaction,
            """
            INSERT INTO replicas (matter_id, replica, user_name, device)
            SELECT $id, COALESCE(MAX(replica), 0) + 1, $user, $device FROM replicas WHERE matter_id = $id
            ON CONFLICT (matter_id, user_name, device) DO NOTHING
            """,
            ct, ("$id", matterId), ("$user", user), ("$device", device));
        var found = await QueryAsync(
            connection, "SELECT replica FROM replicas WHERE matter_id = $id AND user_name = $user AND device = $device",
            r => r.GetInt32(0), ct, ("$id", matterId), ("$user", user), ("$device", device));
        await transaction.CommitAsync(ct);
        return found.Single();
    }

    public async Task<string?> OwnerOfAsync(string matterId, int replica, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        var users = await QueryAsync(
            connection, "SELECT user_name FROM replicas WHERE matter_id = $id AND replica = $replica",
            r => r.GetString(0), ct, ("$id", matterId), ("$replica", replica));
        return users.SingleOrDefault();
    }

    public async Task AppendAsync(string matterId, IReadOnlyList<StoredOp> ops, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var transaction = (SqliteTransaction)await connection.BeginTransactionAsync(ct);
        foreach (var op in ops)
        {
            await InsertOpAsync(connection, transaction, matterId, op, ct);
        }

        await transaction.CommitAsync(ct);
    }

    public async Task<IReadOnlyList<StoredOp>> LogAsync(string matterId, CancellationToken ct, long afterSeq = 0, int limit = -1)
    {
        await using var connection = await database.OpenAsync(ct);
        return await QueryAsync(
            connection, "SELECT seq, author, received_at, body, hash FROM ops WHERE matter_id = $id AND seq > $after ORDER BY seq LIMIT $limit",
            r => new StoredOp(r.GetInt64(0), r.GetString(1), ParseStamp(r.GetString(2)), r.GetString(3), r.GetString(4)),
            ct, ("$id", matterId), ("$after", afterSeq), ("$limit", limit));
    }

    public async Task<IssuedVersion> IssueAsync(
        string matterId, string label, long throughSeq, string fingerprint, string user, DateTimeOffset at, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        await using var transaction = connection.BeginTransaction(deferred: false);
        await RunAsync(
            connection, transaction,
            """
            INSERT INTO versions (matter_id, number, label, through_seq, fingerprint, issued_by, issued_at)
            SELECT $id, COALESCE(MAX(number), 0) + 1, $label, $seq, $print, $user, $at FROM versions WHERE matter_id = $id
            """,
            ct, ("$id", matterId), ("$label", label), ("$seq", throughSeq), ("$print", fingerprint), ("$user", user), ("$at", Stamp(at)));
        var versions = await VersionsAsync(connection, matterId, ct);
        await transaction.CommitAsync(ct);
        return versions[^1];
    }

    public async Task<IReadOnlyList<IssuedVersion>> VersionsAsync(string matterId, CancellationToken ct)
    {
        await using var connection = await database.OpenAsync(ct);
        return await VersionsAsync(connection, matterId, ct);
    }

    private static Task<List<IssuedVersion>> VersionsAsync(SqliteConnection connection, string matterId, CancellationToken ct) =>
        QueryAsync(
            connection, "SELECT number, label, through_seq, fingerprint, issued_by, issued_at FROM versions WHERE matter_id = $id ORDER BY number",
            r => new IssuedVersion(r.GetInt32(0), r.GetString(1), r.GetInt64(2), r.GetString(3), r.GetString(4), ParseStamp(r.GetString(5))),
            ct, ("$id", matterId));

    private static Task InsertOpAsync(SqliteConnection connection, SqliteTransaction transaction, string matterId, StoredOp op, CancellationToken ct)
    {
        var parsed = op.Read();
        return RunAsync(
            connection, transaction,
            """
            INSERT INTO ops (matter_id, seq, replica, counter, last_counter, author, received_at, body, hash)
            VALUES ($id, $seq, $replica, $counter, $last, $author, $at, $body, $hash)
            """,
            ct, ("$id", matterId), ("$seq", op.Seq), ("$replica", parsed.Id.Replica), ("$counter", parsed.Id.Counter), ("$last", parsed.LastCounter),
            ("$author", op.Author), ("$at", Stamp(op.ReceivedAt)), ("$body", op.Body), ("$hash", op.Hash));
    }

    private static string Stamp(DateTimeOffset at) => at.ToUniversalTime().ToString("O", CultureInfo.InvariantCulture);

    private static DateTimeOffset ParseStamp(string text) =>
        DateTimeOffset.Parse(text, CultureInfo.InvariantCulture, DateTimeStyles.RoundtripKind);

#pragma warning disable CA2100 // Every statement in this class is a constant with bound parameters.
    private static async Task RunAsync(
        SqliteConnection connection, SqliteTransaction transaction, string sql, CancellationToken ct, params (string Name, object Value)[] values)
    {
        await using var command = connection.CreateCommand();
        command.CommandText = sql;
        command.Transaction = transaction;
        foreach (var (name, value) in values)
        {
            command.Parameters.AddWithValue(name, value);
        }

        await command.ExecuteNonQueryAsync(ct);
    }

    private static async Task<List<T>> QueryAsync<T>(
        SqliteConnection connection, string sql, Func<SqliteDataReader, T> read, CancellationToken ct, params (string Name, object Value)[] values)
    {
        await using var command = connection.CreateCommand();
        command.CommandText = sql;
        foreach (var (name, value) in values)
        {
            command.Parameters.AddWithValue(name, value);
        }

        var rows = new List<T>();
        await using var reader = await command.ExecuteReaderAsync(ct);
        while (await reader.ReadAsync(ct))
        {
            rows.Add(read(reader));
        }

        return rows;
    }
#pragma warning restore CA2100
}
