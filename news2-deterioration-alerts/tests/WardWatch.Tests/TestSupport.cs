using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Options;
using WardWatch.Application;
using WardWatch.Application.Persistence;
using WardWatch.Application.Services;

namespace WardWatch.Tests;

internal sealed class FixedClock(DateTimeOffset now) : TimeProvider
{
    public DateTimeOffset Now { get; set; } = now;

    public override DateTimeOffset GetUtcNow() => Now;

    public void Advance(TimeSpan by) => Now += by;
}

internal static class Keys
{
    public const string Monitor = "demo-monitor-key";
    public const string Nurse = "demo-nurse-key";
    public const string NurseInCharge = "demo-nic-key";
    public const string Doctor = "demo-doctor-key";
    public const string Outreach = "demo-outreach-key";
    public const string Viewer = "demo-viewer-key";
}

/// <summary>A temp-file SQLite database with the application services wired by hand: no web host.</summary>
internal sealed class TestDb : IDisposable
{
    public static readonly DateTimeOffset T0 = new(2026, 12, 14, 8, 0, 0, TimeSpan.Zero);

    public TestDb(string? path = null, FixedClock? clock = null)
    {
        Path = path ?? System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"wardwatch-{Guid.NewGuid():N}.db");
        Clock = clock ?? new FixedClock(T0);
        Options = Microsoft.Extensions.Options.Options.Create(new WardWatchOptions { ConnectionString = $"Data Source={Path};Pooling=False" });
        Database = new Database(Options, NullLogger<Database>.Instance);
        Store = new WardStore(Database);
        Hub = new EventHub(Options);
        Service = new WardService(Store, Hub, Clock, Options, NullLogger<WardService>.Instance);
    }

    public string Path { get; }

    public FixedClock Clock { get; }

    public IOptions<WardWatchOptions> Options { get; }

    public Database Database { get; }

    public WardStore Store { get; }

    public EventHub Hub { get; }

    public WardService Service { get; }

    public static async Task<TestDb> CreateAsync(string? path = null, FixedClock? clock = null)
    {
        var db = new TestDb(path, clock);
        await db.Database.MigrateAsync();
        await db.Service.LoadAsync();
        return db;
    }

    public void Dispose() => Service.Dispose();
}

/// <summary>The real API on a test server with its own database file and a controllable clock.</summary>
internal sealed class ApiFactory : WebApplicationFactory<Program>
{
    private readonly string _path = Path.Combine(Path.GetTempPath(), $"wardwatch-api-{Guid.NewGuid():N}.db");

    public FixedClock Clock { get; } = new(TestDb.T0);

    public int QueueCapacity { get; init; } = 1000;

    public HttpClient As(string key)
    {
        var client = CreateClient();
        client.DefaultRequestHeaders.Add("X-Api-Key", key);
        return client;
    }

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseSetting("WardWatch:ConnectionString", $"Data Source={_path};Pooling=False");
        builder.UseSetting("WardWatch:SeedDemoWard", "false");
        builder.UseSetting("WardWatch:IngestQueueCapacity", QueueCapacity.ToString(System.Globalization.CultureInfo.InvariantCulture));
        builder.UseSetting("WardWatch:SweepIntervalSeconds", "3600");
        builder.ConfigureServices(services => services.AddSingleton<TimeProvider>(Clock));
    }
}
