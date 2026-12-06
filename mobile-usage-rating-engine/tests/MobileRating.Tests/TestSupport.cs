using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using MobileRating.Application;
using MobileRating.Application.Persistence;
using MobileRating.Application.Services;
using MobileRating.Domain;

namespace MobileRating.Tests;

internal sealed class FixedClock(DateTimeOffset now) : TimeProvider
{
    public DateTimeOffset Now { get; set; } = now;

    public override DateTimeOffset GetUtcNow() => Now;
}

/// <summary>A migrated SQLite database in a temp file plus the application services, disposed after each test.</summary>
internal sealed class TestDb : IAsyncDisposable
{
    public static readonly DateTimeOffset AfterOctober = new(2026, 11, 3, 9, 0, 0, TimeSpan.Zero);

    private TestDb(string path, ServiceProvider provider, FixedClock clock)
    {
        Path = path;
        Provider = provider;
        Clock = clock;
    }

    public string Path { get; }

    public ServiceProvider Provider { get; }

    public FixedClock Clock { get; }

    public RatingService Rating => Provider.GetRequiredService<RatingService>();

    public AccountService Accounts => Provider.GetRequiredService<AccountService>();

    public BillingService Billing => Provider.GetRequiredService<BillingService>();

    public static async Task<TestDb> CreateAsync(int workers = 2, int batchSize = 100, int capacity = 100)
    {
        var path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"rating-test-{Guid.NewGuid():N}.db");
        var clock = new FixedClock(AfterOctober);
        var services = new ServiceCollection();
        services.AddLogging(b => b.SetMinimumLevel(LogLevel.Warning));
        services.AddSingleton(Options.Create(new RatingOptions
        {
            ConnectionString = $"Data Source={path}",
            Workers = workers,
            BatchSize = batchSize,
            ChannelCapacity = capacity,
        }));
        services.AddMobileRating();
        services.AddSingleton<TimeProvider>(clock);
        var provider = services.BuildServiceProvider();
        await provider.GetRequiredService<Database>().MigrateAsync();
        return new TestDb(path, provider, clock);
    }

    public async Task AddAsync(params Subscriber[] subscribers)
    {
        foreach (var s in subscribers)
        {
            await Accounts.UpsertAsync(s);
        }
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

internal static class Build
{
    public static readonly DateTimeOffset Oct2 = new(2026, 10, 2, 9, 0, 0, TimeSpan.Zero);

    public static Subscriber Sub(string plan = "KIT-BASIC", decimal? cap = null, bool premium = false, string msisdn = "447700900001", DateOnly? joined = null) =>
        new(msisdn, plan, joined ?? new DateOnly(2025, 1, 1), cap, premium);

    public static UsageEvent Call(string id, long seconds, string called = "07700900123", string country = "GB", DateTimeOffset? at = null, string msisdn = "447700900001") =>
        new("msc", id, msisdn, UsageType.Voice, at ?? Oct2, seconds, called, country);

    public static UsageEvent Data(string id, long bytes, string country = "GB", DateTimeOffset? at = null, string msisdn = "447700900001") =>
        new("pgw", id, msisdn, UsageType.Data, at ?? Oct2, bytes, null, country);

    public static UsageEvent Text(string id, string called = "07700900123", string country = "GB", DateTimeOffset? at = null) =>
        new("msc", id, "447700900001", UsageType.Sms, at ?? Oct2, 1, called, country);

    public static Plan Plan(string code) => PlanCatalogue.Find(code)!;
}
