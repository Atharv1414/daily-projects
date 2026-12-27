using Gatehouse.Core.Evaluation;
using Microsoft.Data.Sqlite;

namespace Gatehouse.Storage;

/// <summary>
/// Reads relationships as they were at one revision. Rows are never changed in place, so this needs no
/// transaction: a revision that has been committed looks the same for ever.
/// </summary>
internal sealed class SnapshotReader : IRelationshipReader, IDisposable
{
    private const string AtRevision = " AND added_in <= $rev AND (removed_in IS NULL OR removed_in > $rev)";

    private readonly long _revision;
    private readonly SqliteCommand _find;
    private readonly SqliteCommand _subjects;
    private readonly SqliteCommand _sets;
    private readonly SqliteCommand _resources;
    private readonly SqliteConnection _connection;

    public SnapshotReader(SqliteConnection connection, long revision)
    {
        _connection = connection;
        _revision = revision;
        const string Forward = " FROM relationships WHERE resource_type = $rt AND resource_id = $ri AND relation = $rel";
        _find = Prepare("SELECT expires_at" + Forward + " AND subject_type = $st AND subject_id = $si AND subject_relation = $sr" + AtRevision,
            "$rt", "$ri", "$rel", "$st", "$si", "$sr");
        _subjects = Prepare("SELECT subject_type, subject_id, subject_relation, expires_at" + Forward + AtRevision, "$rt", "$ri", "$rel");
        _sets = Prepare("SELECT subject_type, subject_id, subject_relation, expires_at" + Forward + " AND subject_relation <> ''" + AtRevision,
            "$rt", "$ri", "$rel");
        _resources = Prepare(
            "SELECT resource_id, expires_at FROM relationships WHERE subject_type = $st AND subject_id = $si AND subject_relation = $sr"
            + " AND resource_type = $rt AND relation = $rel" + AtRevision,
            "$st", "$si", "$sr", "$rt", "$rel");
    }

    public StoredSubject? Find(ObjectRef resource, string relation, SubjectRef subject)
    {
        Bind(_find, resource.Type, resource.Id, relation, subject.Target.Type, subject.Target.Id, subject.Relation ?? "");
        using var reader = _find.ExecuteReader();
        return reader.Read() ? new StoredSubject(subject, reader.TimeOrNull(0)) : null;
    }

    public IReadOnlyList<StoredSubject> Subjects(ObjectRef resource, string relation, bool setsOnly)
    {
        var command = setsOnly ? _sets : _subjects;
        Bind(command, resource.Type, resource.Id, relation);
        return command.ReadAll(r => new StoredSubject(r.Subject(0), r.TimeOrNull(3)));
    }

    public IReadOnlyList<StoredResource> Resources(SubjectRef subject, string resourceType, string relation)
    {
        Bind(_resources, subject.Target.Type, subject.Target.Id, subject.Relation ?? "", resourceType, relation);
        return _resources.ReadAll(r => new StoredResource(new ObjectRef(resourceType, r.GetString(0)), r.TimeOrNull(1)));
    }

    public IReadOnlyCollection<ObjectRef> ResourcesOfType(string type) =>
        _connection.Query(
            "SELECT DISTINCT resource_id FROM relationships WHERE resource_type = $rt" + AtRevision,
            r => new ObjectRef(type, r.GetString(0)),
            ("$rt", type),
            ("$rev", _revision));

    public void Dispose()
    {
        _find.Dispose();
        _subjects.Dispose();
        _sets.Dispose();
        _resources.Dispose();
        _connection.Dispose();
    }

    private SqliteCommand Prepare(string sql, params ReadOnlySpan<string> names)
    {
        var command = _connection.Command(sql);
        foreach (var name in names)
        {
            command.Parameters.Add(name, SqliteType.Text);
        }

        command.Parameters.AddWithValue("$rev", _revision);
        command.Prepare();
        return command;
    }

    private static void Bind(SqliteCommand command, params ReadOnlySpan<string> values)
    {
        for (var i = 0; i < values.Length; i++)
        {
            command.Parameters[i].Value = values[i];
        }
    }
}
