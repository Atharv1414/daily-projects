using Gatehouse.Core.Schemas;
using Gatehouse.Storage;
using Microsoft.Data.Sqlite;

namespace Gatehouse.Cli;

/// <summary>A clock that starts on the generator's date and can be moved on.</summary>
internal sealed class DemoClock : TimeProvider
{
    public DateTimeOffset Now { get; set; } = CollegeGenerator.Now;

    public override DateTimeOffset GetUtcNow() => Now;
}

/// <summary>A temporary database filled with an invented college group. Deleted at the end.</summary>
internal sealed class Sandbox : IDisposable
{
    private readonly DirectoryInfo _folder = Directory.CreateTempSubdirectory("gatehouse-");

    public Sandbox(string rules, int students, int cacheCapacity = 200_000)
    {
        Clock = new DemoClock { Now = CollegeGenerator.Now.AddDays(-30) };
        Store = new RelationshipStore(new Database(Path.Combine(_folder.FullName, "demo.db")), Clock);
        Store.PublishSchema(Schema.Compile(rules), "data-protection-office", null);
        College = new CollegeGenerator(students);
        var facts = College.Generate().ToList();
        Facts = facts.Count;
        Store.Import("admissions-sync", facts);
        Clock.Now = CollegeGenerator.Now;
        Service = new PermissionService(Store, Clock, new PermissionOptions { CacheCapacity = cacheCapacity });
    }

    public DemoClock Clock { get; }

    public CollegeGenerator College { get; }

    public int Facts { get; }

    public RelationshipStore Store { get; }

    public PermissionService Service { get; }

    public void Dispose()
    {
        SqliteConnection.ClearAllPools();
        _folder.Delete(recursive: true);
    }
}
