using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using Mrp.Application;
using Mrp.Application.Persistence;
using Mrp.Application.Services;
using Mrp.Domain;

namespace Mrp.Tests;

/// <summary>A migrated SQLite database in a temp file, seeded with Forgeworth Pumps, plus the application services.</summary>
internal sealed class TestDb : IAsyncDisposable
{
    private TestDb(string path, ServiceProvider provider)
    {
        Path = path;
        Provider = provider;
    }

    public string Path { get; }

    public ServiceProvider Provider { get; }

    public MrpStore Store => Provider.GetRequiredService<MrpStore>();

    public PlanningService Planning => Provider.GetRequiredService<PlanningService>();

    public DemandService Demands => Provider.GetRequiredService<DemandService>();

    public static async Task<TestDb> CreateAsync(int weeks = 26)
    {
        var path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"mrp-test-{Guid.NewGuid():N}.db");
        var services = new ServiceCollection();
        services.AddLogging(b => b.SetMinimumLevel(LogLevel.Warning));
        services.AddSingleton(Options.Create(new MrpOptions { ConnectionString = $"Data Source={path}", HorizonWeeks = weeks }));
        services.AddMrp();
        var provider = services.BuildServiceProvider();
        await provider.GetRequiredService<Database>().MigrateAsync();
        await provider.GetRequiredService<MrpStore>().SeedAsync(DemoData.Build(weeks: weeks));
        return new TestDb(path, provider);
    }

    public async ValueTask DisposeAsync()
    {
        await Provider.DisposeAsync();
        SqliteConnection.ClearAllPools();
        foreach (var f in new[] { Path, Path + "-wal", Path + "-shm" })
        {
            File.Delete(f);
        }
    }
}

/// <summary>The real API host over a temp database seeded on start-up.</summary>
public sealed class ApiFactory : WebApplicationFactory<Program>
{
    public const string Planner = "planner-demo-key";
    public const string Viewer = "viewer-demo-key";

    private readonly string _path = Path.Combine(Path.GetTempPath(), $"mrp-api-{Guid.NewGuid():N}.db");

    protected override void ConfigureWebHost(IWebHostBuilder builder) =>
        builder.UseSetting("Mrp:ConnectionString", $"Data Source={_path}");

    public HttpClient Client(string? key)
    {
        var client = CreateClient();
        if (key is not null)
        {
            client.DefaultRequestHeaders.Add("X-Api-Key", key);
        }

        return client;
    }

    public override async ValueTask DisposeAsync()
    {
        await base.DisposeAsync();
        SqliteConnection.ClearAllPools();
        foreach (var f in new[] { _path, _path + "-wal", _path + "-shm" })
        {
            File.Delete(f);
        }
    }
}
