using AdDecisioning.Application;
using AdDecisioning.Application.Persistence;
using AdDecisioning.Application.Services;
using AdDecisioning.Domain;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;

namespace AdDecisioning.Tests;

internal sealed class FixedClock(DateTimeOffset now) : TimeProvider
{
    public DateTimeOffset Now { get; set; } = now;

    public override DateTimeOffset GetUtcNow() => Now;
}

internal static class Times
{
    /// <summary>Thursday 10 December 2026, 19:30 UK (GMT, so also UTC): prime time, before the HFSS watershed ends.</summary>
    public static readonly DateTimeOffset Evening = new(2026, 12, 10, 19, 30, 0, TimeSpan.Zero);

    public static readonly DateTimeOffset Late = new(2026, 12, 10, 21, 30, 0, TimeSpan.Zero);
}

internal static class Build
{
    public static readonly DateTimeOffset Start = Kestrelview.WeekStart;
    public static readonly DateTimeOffset End = Kestrelview.WeekEnd;

    public static LineItem Line(
        string id,
        Tier tier = Tier.Standard,
        AdCategory category = AdCategory.Retail,
        long cpm = 1000,
        long goal = 1_000_000,
        string? advertiser = null,
        int[]? lengths = null,
        Targeting? targeting = null,
        FrequencyCap? cap = null,
        bool first = false) =>
        new(id, advertiser ?? $"adv-{id}", tier, category, tier == Tier.House ? 0 : cpm, tier == Tier.House ? 0 : goal, Start, End,
            (lengths ?? [30]).Select(l => new Creative($"{id}-{l}", l)).ToArray(), targeting ?? Targeting.Anyone, cap, first);

    public static AdRequest Request(
        string id = "r1",
        string household = "hh-1",
        DateTimeOffset? at = null,
        string genre = "drama",
        AgeRating rating = AgeRating.Fifteen,
        bool kids = false,
        int pod = 120,
        int slots = 5,
        string region = "London",
        Device device = Device.ConnectedTv,
        BreakPosition position = BreakPosition.MidRoll) =>
        new(id, household, region, device, "c-1", genre, rating, kids, position, pod, slots, at ?? Times.Evening);

    public static DecisionEngine Engine(BudgetLedger? ledger = null, FrequencyStore? frequency = null, IPodAssembler? assembler = null, int maxAdSecondsPerHour = 720, bool shadow = true) =>
        new(ledger ?? new BudgetLedger(), frequency ?? new FrequencyStore(TimeSpan.FromHours(24)), new PacingController(TrafficCurve.UkStreaming), assembler ?? new KnapsackPodAssembler(), new EngineSettings(maxAdSecondsPerHour, UseShadowPrices: shadow));

    public static Candidate Cand(string id, Tier tier, AdCategory category, long value, string? advertiser = null, params int[] lengths) =>
        new(Line(id, tier, category, value, advertiser: advertiser, lengths: lengths.Length == 0 ? [30] : lengths), (lengths.Length == 0 ? [30] : lengths).Select(l => new Creative($"{id}-{l}", l)).ToArray(), value);
}

/// <summary>A migrated SQLite database in a temp file with the application services, no host.</summary>
internal sealed class TestDb : IAsyncDisposable
{
    private TestDb(string path, ServiceProvider provider, FixedClock clock, bool ownsFile)
    {
        OwnsFile = ownsFile;
        Path = path;
        Provider = provider;
        Clock = clock;
    }

    public string Path { get; }

    /// <summary>False when the caller passed a path to reuse across "restarts"; the caller deletes it.</summary>
    public bool OwnsFile { get; }

    public ServiceProvider Provider { get; }

    public FixedClock Clock { get; }

    public T Get<T>()
        where T : notnull => Provider.GetRequiredService<T>();

    public static async Task<TestDb> CreateAsync(string? path = null, bool seed = true)
    {
        var owns = path is null;
        path ??= System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"adserver-test-{Guid.NewGuid():N}.db");
        var clock = new FixedClock(Times.Evening);
        var services = new ServiceCollection();
        services.AddLogging(b => b.SetMinimumLevel(LogLevel.Warning));
        services.AddSingleton(Options.Create(new AdServerOptions { ConnectionString = $"Data Source={path}" }));
        services.AddAdServer();
        services.AddSingleton<TimeProvider>(clock);
        var provider = services.BuildServiceProvider();
        await provider.GetRequiredService<Database>().MigrateAsync();
        if (seed)
        {
            foreach (var line in Kestrelview.Book())
            {
                await provider.GetRequiredService<AdStore>().UpsertLineItemAsync(line, null, clock.Now);
            }
        }

        await provider.GetRequiredService<EngineState>().RehydrateAsync(clock.Now);
        return new TestDb(path, provider, clock, owns);
    }

    /// <summary>Runs the writer over whatever is queued, as the background worker would.</summary>
    public async Task DrainAsync()
    {
        var channel = Get<WriteChannel>();
        var items = new List<WriteItem>();
        while (channel.Reader.TryRead(out var item))
        {
            items.Add(item);
        }

        await Get<WriterWorker>().ProcessAsync(items, CancellationToken.None);
    }

    public async Task<SqliteConnection> OpenAsync() => await Get<Database>().OpenAsync();

    public async ValueTask DisposeAsync()
    {
        await Provider.DisposeAsync();
        SqliteConnection.ClearAllPools();
        if (OwnsFile)
        {
            Delete(Path);
        }
    }

    public static void Delete(string path)
    {
        SqliteConnection.ClearAllPools();
        foreach (var f in new[] { path, path + "-wal", path + "-shm" })
        {
            File.Delete(f);
        }
    }
}

/// <summary>The real API host over a temp database with a fixed clock.</summary>
internal sealed class ApiFactory : WebApplicationFactory<Program>
{
    public const string Player = "dev-player-key";
    public const string Trafficker = "dev-trafficker-key";
    public const string Viewer = "dev-viewer-key";

    private readonly string _path = Path.Combine(Path.GetTempPath(), $"adserver-api-{Guid.NewGuid():N}.db");

    public FixedClock Clock { get; } = new(Times.Evening);

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseSetting("AdServer:ConnectionString", $"Data Source={_path}");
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

    public Task FlushAsync() => Services.GetRequiredService<WriteChannel>().FlushAsync();

    public override async ValueTask DisposeAsync()
    {
        await base.DisposeAsync();
        TestDb.Delete(_path);
    }
}
