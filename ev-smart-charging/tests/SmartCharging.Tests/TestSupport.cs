using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using SmartCharging.Application;
using SmartCharging.Application.Persistence;
using SmartCharging.Application.Services;
using SmartCharging.Domain;

namespace SmartCharging.Tests;

internal sealed class FixedClock(DateTimeOffset now) : TimeProvider
{
    public DateTimeOffset Now { get; set; } = now;

    public override DateTimeOffset GetUtcNow() => Now;
}

internal static class Times
{
    /// <summary>Monday 7 December 2026, 15:10 UTC (inside the 15:00 slot).</summary>
    public static readonly DateTimeOffset Afternoon = new(2026, 12, 7, 15, 10, 0, TimeSpan.Zero);
}

/// <summary>A migrated SQLite database in a temp file with the seeded depot and the application services.</summary>
internal sealed class TestDb : IAsyncDisposable
{
    private TestDb(string path, ServiceProvider provider, FixedClock clock)
    {
        Path = path;
        Provider = provider;
        Clock = clock;
    }

    public string Path { get; }

    public ServiceProvider Provider { get; }

    public FixedClock Clock { get; }

    public ChargingStore Store => Provider.GetRequiredService<ChargingStore>();

    public SessionService Sessions => Provider.GetRequiredService<SessionService>();

    public PlanningService Planning => Provider.GetRequiredService<PlanningService>();

    public ReplanRequests Replans => Provider.GetRequiredService<ReplanRequests>();

    public static async Task<TestDb> CreateAsync(int horizonSlots = 48)
    {
        var path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"charging-test-{Guid.NewGuid():N}.db");
        var clock = new FixedClock(Times.Afternoon);
        var services = new ServiceCollection();
        services.AddLogging(b => b.SetMinimumLevel(LogLevel.Warning));
        services.AddSingleton(Options.Create(new ChargingOptions { ConnectionString = $"Data Source={path}", HorizonSlots = horizonSlots }));
        services.AddSmartCharging();
        services.AddSingleton<TimeProvider>(clock);
        var provider = services.BuildServiceProvider();
        await provider.GetRequiredService<Database>().MigrateAsync();
        await provider.GetRequiredService<ChargingStore>().SeedSiteAsync(Calderbrook.Site, Calderbrook.Chargers);
        return new TestDb(path, provider, clock);
    }

    public async Task<SqliteConnection> OpenAsync() => await Provider.GetRequiredService<Database>().OpenAsync();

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

/// <summary>The real API host over a temp database, with a fixed clock and the re-plan debounce switched off.</summary>
internal sealed class ApiFactory : WebApplicationFactory<Program>
{
    public const string Operator = "dev-operator-key";
    public const string ChargePoint = "dev-chargepoint-key";
    public const string Viewer = "dev-viewer-key";

    private readonly string _path = Path.Combine(Path.GetTempPath(), $"charging-api-{Guid.NewGuid():N}.db");

    public FixedClock Clock { get; } = new(Times.Afternoon);

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseSetting("Charging:ConnectionString", $"Data Source={_path}");
        builder.UseSetting("Charging:ReplanDebounceMilliseconds", "0");
        builder.ConfigureServices(s => s.AddSingleton<TimeProvider>(Clock));
    }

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

internal static class Build
{
    public static readonly SiteTopology TinySite = new("tiny", "Tiny", 1000, [new Feeder("a", 1000), new Feeder("b", 1000)]);

    /// <summary>A hand-sized problem: flat prices unless given, generous headroom unless given.</summary>
    public static PlanningProblem Problem(IReadOnlyList<SessionDemand> sessions, decimal[]? prices = null, double[]? headroom = null, double[]? carbon = null, SiteTopology? site = null, decimal carbonPrice = 0m)
    {
        var slots = prices?.Length ?? headroom?.Length ?? 4;
        return new PlanningProblem(
            site ?? TinySite,
            Times.Afternoon,
            prices ?? Enumerable.Repeat(10m, slots).ToArray(),
            carbon ?? Enumerable.Repeat(100.0, slots).ToArray(),
            headroom ?? Enumerable.Repeat(1000.0, slots).ToArray(),
            sessions,
            carbonPrice);
    }

    /// <summary>A session in kWh terms. maxKw 2 = 1 kWh per slot, which keeps hand calculations easy.</summary>
    public static SessionDemand Session(string id, int first, int end, double kwh, double maxKw = 2, double? floorKwh = null, Priority priority = Priority.Staff, string feeder = "a") =>
        new(id, feeder, first, end, (long)(kwh * 1000), (long)((floorKwh ?? 0) * 1000), maxKw, priority);

    public static PlanningProblem Day(int seed, double busy = 1.0, IEnumerable<FlexEvent>? flex = null)
    {
        var noon = new DateTimeOffset(2026, 11, 2, 12, 0, 0, TimeSpan.Zero).AddDays(seed % 28);
        return Calderbrook.Problem(noon, 60, Calderbrook.Day(noon, seed, busy), seed, flex);
    }

    public static StartSessionRequest Plug(string charger, string id, double kwh = 30, double hours = 12, Priority priority = Priority.Fleet, double? floor = null) =>
        new(id, charger, "CB71 VAN", priority, null, Times.Afternoon.AddHours(hours), kwh, floor, 22);
}
