using System.Collections.Concurrent;
using System.Security.Cryptography;
using System.Text;
using Gatehouse.Core.Evaluation;
using Gatehouse.Core.Schemas;
using Microsoft.Data.Sqlite;

namespace Gatehouse.Storage;

public enum ChangeKind
{
    /// <summary>Add it, or replace its end date. Fine if it is already there.</summary>
    Put,

    /// <summary>Add it. An error if it is already there.</summary>
    Create,

    /// <summary>End it. Fine if it is not there.</summary>
    Remove,
}

public sealed record Change(ChangeKind Kind, Relationship Relationship);

/// <summary>Something that must be true for the write to go ahead, checked in the same transaction.</summary>
public sealed record Precondition(Relationship Relationship, bool MustExist);

public sealed record WriteRequest(
    string Actor, IReadOnlyList<Change> Changes, IReadOnlyList<Precondition>? Preconditions = null, string? Reason = null, string? IdempotencyKey = null);

public sealed record HistoryEvent(long Revision, DateTimeOffset At, string Actor, string? Reason, bool Added, Relationship Relationship);

public sealed record RevisionInfo(long Revision, DateTimeOffset CommittedAt);

/// <summary>Versioned storage. Every write makes one new revision, and every old revision stays readable.</summary>
public sealed class RelationshipStore
{
    public const int MaxChanges = 1000;

    private const int MaxRememberedRevisions = 10_000;

    private readonly Database _database;
    private readonly TimeProvider _time;
    private readonly ConcurrentDictionary<long, Schema> _compiled = new();
    private readonly ConcurrentDictionary<long, (Schema Schema, long Revision)> _schemaInForce = new();
    private volatile TaskCompletionSource _written = new(TaskCreationOptions.RunContinuationsAsynchronously);

    public RelationshipStore(Database database, TimeProvider time)
    {
        _database = database;
        _time = time;
        database.Migrate();
        using var connection = database.Open();
        using var transaction = connection.BeginTransaction(deferred: false);
        connection.Run("INSERT INTO store (id) SELECT $id WHERE NOT EXISTS (SELECT 1 FROM store)", ("$id", Guid.NewGuid().ToString("N")[..8]));
        Id = connection.Scalar<string>("SELECT id FROM store")!;
        transaction.Commit();
    }

    /// <summary>Marks tokens, so one from the test system is not believed by the live one.</summary>
    public string Id { get; }

    /// <summary>Completes after the next write by this process.</summary>
    public Task NextWrite => _written.Task;

    public RevisionInfo Head()
    {
        using var connection = _database.Open();
        return HeadOf(connection);
    }

    /// <summary>The newest revision that existed at a moment in the past.</summary>
    public RevisionInfo RevisionAt(DateTimeOffset moment)
    {
        using var connection = _database.Open();
        var found = connection.Query(
            "SELECT revision, committed_at FROM revisions WHERE committed_at <= $at ORDER BY committed_at DESC, revision DESC LIMIT 1",
            r => new RevisionInfo(r.GetInt64(0), r.TimeOrNull(1)!.Value),
            ("$at", moment.ToUnixTimeMilliseconds()));
        return found.Count == 1 ? found[0] : throw new InvalidRequestException("There are no records from that time.");
    }

    public (Schema Schema, long Revision) SchemaAt(long revision)
    {
        // Which rules applied at a revision never changes, so the answer can be kept.
        if (_schemaInForce.TryGetValue(revision, out var known))
        {
            return known;
        }

        using var connection = _database.Open();
        var found = connection.Query(
            "SELECT revision, body FROM schemas WHERE revision <= $rev ORDER BY revision DESC LIMIT 1",
            r => (Revision: r.GetInt64(0), Body: r.GetString(1)),
            ("$rev", revision));
        if (found.Count == 0)
        {
            throw new ConflictException("No rule book has been published yet.");
        }

        if (_schemaInForce.Count >= MaxRememberedRevisions)
        {
            _schemaInForce.Clear();
        }

        var inForce = (_compiled.GetOrAdd(found[0].Revision, _ => Schema.Compile(found[0].Body)), found[0].Revision);
        return _schemaInForce[revision] = inForce;
    }

    /// <summary>A reader frozen at a revision. Dispose it after use.</summary>
    public T Read<T>(long revision, Func<IRelationshipReader, T> work)
    {
        using var reader = new SnapshotReader(_database.Open(), revision);
        return work(reader);
    }

    /// <summary>All relationships live at a revision, for work that will look at most of them anyway.</summary>
    public MemoryRelationships Load(long revision)
    {
        using var connection = _database.Open();
        return new MemoryRelationships(LiveAt(connection, revision));
    }

    public long Write(WriteRequest request)
    {
        if (request.Changes.Count is 0 or > MaxChanges)
        {
            throw new InvalidRequestException($"Send between 1 and {MaxChanges} changes.");
        }

        if (request.Changes.DistinctBy(c => c.Relationship with { ExpiresAt = null }).Count() != request.Changes.Count)
        {
            throw new InvalidRequestException("The same relationship appears twice in one request.");
        }

        var hash = request.IdempotencyKey is null ? null : Fingerprint(request);
        return InWriteTransaction(connection =>
        {
            if (hash is not null && Replay(connection, request, hash) is { } earlier)
            {
                return earlier;
            }

            var (schema, _) = SchemaAt(HeadOf(connection).Revision);
            foreach (var change in request.Changes)
            {
                // Removing is always allowed, or a mistake could outlive the rule that permitted it.
                if (change.Kind != ChangeKind.Remove && schema.Reject(change.Relationship) is { } problem)
                {
                    throw new InvalidRequestException($"{change.Relationship}: {problem}");
                }
            }

            foreach (var condition in request.Preconditions ?? [])
            {
                var active = FindLive(connection, condition.Relationship) is { } live && live.IsActiveAt(_time.GetUtcNow());
                if (active != condition.MustExist)
                {
                    throw new ConflictException($"{condition.Relationship} {(condition.MustExist ? "does not exist" : "exists")}. Nothing was changed.");
                }
            }

            var revision = NewRevision(connection, request.Actor, request.Reason);
            foreach (var change in request.Changes)
            {
                Apply(connection, revision, change, _time.GetUtcNow());
            }

            if (hash is not null)
            {
                connection.Run(
                    "INSERT INTO idempotency_keys (actor, idempotency_key, request_hash, revision) VALUES ($a, $k, $h, $r)",
                    ("$a", request.Actor), ("$k", request.IdempotencyKey), ("$h", hash), ("$r", revision));
            }

            return revision;
        });
    }

    public (Impact Impact, string Code, long Revision) PreviewSchema(Schema proposed)
    {
        var head = Head();
        return Preview(proposed, head.Revision, () => Load(head.Revision));
    }

    /// <summary>
    /// Publishes a rule book. The effect is worked out again inside the write transaction, and the code
    /// must match: if a relationship changed since the preview in a way that matters, the publisher has to look again.
    /// </summary>
    public (long Revision, Impact Impact) PublishSchema(Schema proposed, string actor, string? approvalCode, string? reason = null) =>
        InWriteTransaction(connection =>
        {
            var head = HeadOf(connection).Revision;
            var live = LiveAt(connection, head);
            foreach (var relationship in live)
            {
                if (proposed.Reject(relationship) is { } problem)
                {
                    throw new ConflictException($"The new rules cannot hold existing data. {relationship}: {problem}");
                }
            }

            var (impact, code, _) = Preview(proposed, head, () => new MemoryRelationships(live));
            if (impact.Gained.Count + impact.Lost.Count > 0 && approvalCode != code)
            {
                throw new ConflictException(
                    $"{impact.Gained.Count} gain and {impact.Lost.Count} lose access. " +
                    (approvalCode is null ? "Preview the change and send its approval code." : "The approval code is for a different set of changes. Preview it again."));
            }

            var revision = NewRevision(connection, actor, reason ?? "rules published");
            connection.Run("INSERT INTO schemas (revision, body) VALUES ($r, $b)", ("$r", revision), ("$b", proposed.Text));
            return (revision, impact);
        });

    /// <summary>Everything written after a revision, oldest first.</summary>
    public IReadOnlyList<HistoryEvent> HistoryAfter(long revision, int limit)
    {
        using var connection = _database.Open();
        return connection.Query(
            """
            WITH events AS (
                SELECT added_in AS revision, 1 AS added, * FROM relationships WHERE added_in > $after
                UNION ALL
                SELECT removed_in AS revision, 0 AS added, * FROM relationships WHERE removed_in > $after
            ),
            page AS (
                -- Whole revisions only: a page never stops half-way through somebody's write.
                SELECT max(revision) AS last_revision
                FROM (SELECT revision FROM events ORDER BY revision LIMIT $limit)
            )
            SELECT e.revision, r.committed_at, r.actor, r.reason, e.added,
                   e.resource_type, e.resource_id, e.relation, e.subject_type, e.subject_id, e.subject_relation, e.expires_at
            FROM events AS e
            INNER JOIN revisions AS r USING (revision)
            WHERE e.revision <= (SELECT last_revision FROM page)
            ORDER BY e.revision, e.added, e.resource_type, e.resource_id, e.relation, e.subject_type, e.subject_id
            """,
            r => new HistoryEvent(
                r.GetInt64(0),
                r.TimeOrNull(1)!.Value,
                r.GetString(2),
                r.IsDBNull(3) ? null : r.GetString(3),
                r.GetInt64(4) == 1,
                new Relationship(new ObjectRef(r.GetString(5), r.GetString(6)), r.GetString(7), r.Subject(8), r.TimeOrNull(11))),
            ("$after", revision),
            ("$limit", limit));
    }

    /// <summary>Loads many relationships as one revision, for the first import.</summary>
    public long Import(string actor, IEnumerable<Relationship> relationships) =>
        InWriteTransaction(connection =>
        {
            var (schema, _) = SchemaAt(HeadOf(connection).Revision);
            var revision = NewRevision(connection, actor, "import");
            foreach (var relationship in relationships)
            {
                if (schema.Reject(relationship) is { } problem)
                {
                    throw new InvalidRequestException($"{relationship}: {problem}");
                }

                Insert(connection, revision, relationship);
            }

            return revision;
        });

    private (Impact Impact, string Code, long Revision) Preview(Schema proposed, long revision, Func<MemoryRelationships> load)
    {
        Schema current;
        try
        {
            (current, _) = SchemaAt(revision);
        }
        catch (ConflictException)
        {
            var nothing = new Impact([], [], 0);
            return (nothing, nothing.ApprovalCode(proposed), revision);
        }

        var impact = ImpactAnalyser.Compare(current, proposed, load(), _time.GetUtcNow());
        return (impact, impact.ApprovalCode(proposed), revision);
    }

    private T InWriteTransaction<T>(Func<SqliteConnection, T> work)
    {
        T result;
        using (var connection = _database.Open())
        {
            // BEGIN IMMEDIATE: whatever the work checks is still true when it writes.
            using var transaction = connection.BeginTransaction(deferred: false);
            result = work(connection);
            transaction.Commit();
        }

        Interlocked.Exchange(ref _written, new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously)).TrySetResult();
        return result;
    }

    private static RevisionInfo HeadOf(SqliteConnection connection) =>
        connection.Query(
            "SELECT revision, committed_at FROM revisions ORDER BY revision DESC LIMIT 1",
            r => new RevisionInfo(r.GetInt64(0), r.TimeOrNull(1)!.Value)).FirstOrDefault() ?? new RevisionInfo(0, DateTimeOffset.UnixEpoch);

    /// <summary>A clock that steps back must not make a later write look earlier.</summary>
    private long NewRevision(SqliteConnection connection, string actor, string? reason) =>
        connection.Scalar<long>(
            """
            INSERT INTO revisions (committed_at, actor, reason)
            VALUES (max($now, coalesce((SELECT max(committed_at) FROM revisions), 0)), $actor, $reason)
            RETURNING revision
            """,
            ("$now", _time.GetUtcNow().ToUnixTimeMilliseconds()), ("$actor", actor), ("$reason", reason));

    private static void Apply(SqliteConnection connection, long revision, Change change, DateTimeOffset now)
    {
        var live = FindLive(connection, change.Relationship);
        if (change.Kind == ChangeKind.Create && live is not null && live.IsActiveAt(now))
        {
            throw new ConflictException($"{change.Relationship} already exists. Nothing was changed.");
        }

        if (change.Kind != ChangeKind.Remove && live is not null && SameEnd(live, change.Relationship))
        {
            return;
        }

        if (live is not null)
        {
            connection.Run(
                "UPDATE relationships SET removed_in = $rev WHERE " + Identity + " AND removed_in IS NULL",
                [.. Parameters(change.Relationship), ("$rev", revision)]);
        }

        if (change.Kind != ChangeKind.Remove)
        {
            Insert(connection, revision, change.Relationship);
        }
    }

    private static bool SameEnd(Relationship a, Relationship b) =>
        a.ExpiresAt?.ToUnixTimeMilliseconds() == b.ExpiresAt?.ToUnixTimeMilliseconds();

    private static void Insert(SqliteConnection connection, long revision, Relationship relationship) =>
        connection.Run(
            """
            INSERT INTO relationships
                (resource_type, resource_id, relation, subject_type, subject_id, subject_relation, expires_at, added_in)
            VALUES ($rt, $ri, $rel, $st, $si, $sr, $exp, $rev)
            """,
            [.. Parameters(relationship), ("$exp", relationship.ExpiresAt?.ToUnixTimeMilliseconds()), ("$rev", revision)]);

    private const string Identity =
        "resource_type = $rt AND resource_id = $ri AND relation = $rel AND subject_type = $st AND subject_id = $si AND subject_relation = $sr";

    private static Relationship? FindLive(SqliteConnection connection, Relationship wanted) =>
        connection.Query(
            "SELECT expires_at FROM relationships WHERE " + Identity + " AND removed_in IS NULL",
            r => wanted with { ExpiresAt = r.TimeOrNull(0) },
            Parameters(wanted)).FirstOrDefault();

    private static List<Relationship> LiveAt(SqliteConnection connection, long revision) =>
        connection.Query(
            """
            SELECT resource_type, resource_id, relation, subject_type, subject_id, subject_relation, expires_at
            FROM relationships
            WHERE added_in <= $rev AND (removed_in IS NULL OR removed_in > $rev)
            """,
            r => new Relationship(new ObjectRef(r.GetString(0), r.GetString(1)), r.GetString(2), r.Subject(3), r.TimeOrNull(6)),
            ("$rev", revision));

    private static (string, object?)[] Parameters(Relationship r) =>
    [
        ("$rt", r.Resource.Type), ("$ri", r.Resource.Id), ("$rel", r.Relation),
        ("$st", r.Subject.Target.Type), ("$si", r.Subject.Target.Id), ("$sr", r.Subject.Relation ?? ""),
    ];

    private static long? Replay(SqliteConnection connection, WriteRequest request, string hash)
    {
        var earlier = connection.Query(
            "SELECT request_hash, revision FROM idempotency_keys WHERE actor = $a AND idempotency_key = $k",
            r => (Hash: r.GetString(0), Revision: r.GetInt64(1)),
            ("$a", request.Actor), ("$k", request.IdempotencyKey));
        return earlier.Count == 0
            ? null
            : earlier[0].Hash == hash
                ? earlier[0].Revision
                : throw new ConflictException("This idempotency key was used for a different request.");
    }

    private static string Fingerprint(WriteRequest request)
    {
        var text = new StringBuilder().Append(request.Reason).Append('\n');
        foreach (var change in request.Changes)
        {
            text.Append(change.Kind).Append(' ').Append(change.Relationship).Append(' ').Append(change.Relationship.ExpiresAt?.ToUnixTimeMilliseconds()).Append('\n');
        }

        foreach (var condition in request.Preconditions ?? [])
        {
            text.Append(condition.MustExist).Append(' ').Append(condition.Relationship).Append('\n');
        }

        return Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(text.ToString())));
    }
}
