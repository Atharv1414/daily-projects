using Gatehouse.Core.Schemas;
using Gatehouse.Storage;
using Microsoft.Data.Sqlite;

namespace Gatehouse.Tests;

public sealed class FakeTime(DateTimeOffset start) : TimeProvider
{
    public DateTimeOffset Now { get; set; } = start;

    public override DateTimeOffset GetUtcNow() => Now;
}

/// <summary>A store in a temporary file, with the college rules published and a clock the test controls.</summary>
public sealed class TestStore : IDisposable
{
    public static readonly DateTimeOffset Start = new(2026, 10, 5, 9, 0, 0, TimeSpan.Zero);
    public static readonly string CollegeRules = File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "policy", "college.gate"));

    private readonly string _path = Path.Combine(Path.GetTempPath(), $"gatehouse-{Guid.NewGuid():N}.db");

    public TestStore(string? rules = null)
    {
        Time = new FakeTime(Start);
        Database = new Database(_path);
        Store = new RelationshipStore(Database, Time);
        Store.PublishSchema(Schema.Compile(rules ?? CollegeRules), "test", null);
        Service = NewService();
    }

    public FakeTime Time { get; }

    public Database Database { get; }

    public RelationshipStore Store { get; }

    public PermissionService Service { get; }

    public PermissionService NewService(int cache = 10_000) => new(Store, Time, new PermissionOptions { CacheCapacity = cache });

    public string Put(params string[] facts) => Write(ChangeKind.Put, facts);

    public string Remove(params string[] facts) => Write(ChangeKind.Remove, facts);

    public string PutUntil(string fact, DateTimeOffset until) =>
        Service.TokenFor(Store.Write(new WriteRequest("test", [new Change(ChangeKind.Put, Relationship.Parse(fact, until))])));

    public bool Can(string subject, string permission, string resource, Freshness? freshness = null) =>
        Service.Check([Ask(subject, permission, resource)], freshness ?? Freshness.Now).Allowed[0];

    public static Question Ask(string subject, string permission, string resource) =>
        new(ObjectRef.Parse(subject), permission, ObjectRef.Parse(resource));

    public void Dispose()
    {
        SqliteConnection.ClearAllPools();
        foreach (var suffix in new[] { "", "-wal", "-shm" })
        {
            File.Delete(_path + suffix);
        }
    }

    private string Write(ChangeKind kind, string[] facts) =>
        Service.TokenFor(Store.Write(new WriteRequest("test", [.. facts.Select(f => new Change(kind, Relationship.Parse(f)))])));
}
