using System.Net.Http.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using Timetabling.Application;
using Timetabling.Application.Persistence;
using Timetabling.Application.Services;
using Timetabling.Domain;

namespace Timetabling.Tests;

/// <summary>Small hand-made problems whose answers can be worked out by hand or by brute force.</summary>
internal static class Tiny
{
    /// <summary>Two days of three periods, a break after P1, lunch after P2.</summary>
    public static readonly Week Week = new(2, 3, [0], 1);

    public static Problem Problem(
        IReadOnlyList<Activity> activities,
        IReadOnlyList<Teacher>? teachers = null,
        IReadOnlyList<Room>? rooms = null,
        IReadOnlyList<Group>? groups = null,
        SoftWeights? weights = null,
        Week? week = null) => new(
        "Tiny school",
        week ?? Week,
        teachers ?? [new Teacher("T1", "Ms One", ["Maths", "English"], 6, []), new Teacher("T2", "Mr Two", ["Maths", "English", "Science"], 6, [])],
        rooms ?? [new Room("R1", RoomKind.General, 30), new Room("R2", RoomKind.General, 30), new Room("LAB", RoomKind.Science, 30)],
        groups ?? [new Group("7A", 7, 25), new Group("7B", 7, 25)],
        activities,
        weights ?? new SoftWeights());

    public static Activity Lesson(string id, string subject, string group, string teacher, int length = 1, RoomKind kind = RoomKind.General, int size = 25, bool morning = false, int? pinned = null) =>
        new(id, subject, [group], [new Session(teacher, kind, size)], length, morning, pinned);
}

internal sealed class FixedClock(DateTimeOffset now) : TimeProvider
{
    public DateTimeOffset Now { get; set; } = now;

    public override DateTimeOffset GetUtcNow() => Now;
}

/// <summary>A migrated SQLite database in a temp file with the application services but no background worker.</summary>
internal sealed class TestDb : IAsyncDisposable
{
    private TestDb(string path, ServiceProvider provider)
    {
        Path = path;
        Provider = provider;
    }

    public string Path { get; }

    public ServiceProvider Provider { get; }

    public T Get<T>()
        where T : notnull => Provider.GetRequiredService<T>();

    public static async Task<TestDb> CreateAsync(int queueCapacity = 16)
    {
        var path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"timetabling-test-{Guid.NewGuid():N}.db");
        var services = new ServiceCollection();
        services.AddLogging(b => b.SetMinimumLevel(LogLevel.Warning));
        services.AddSingleton(Options.Create(new TimetablingOptions { ConnectionString = $"Data Source={path};Pooling=False", QueueCapacity = queueCapacity, ProgressEvery = 1_000 }));
        services.AddTimetabling();
        services.AddSingleton<TimeProvider>(new FixedClock(new DateTimeOffset(2026, 12, 7, 8, 0, 0, TimeSpan.Zero)));
        services.AddSingleton<SolveWorker>();
        var provider = services.BuildServiceProvider();
        await provider.GetRequiredService<Database>().MigrateAsync();
        return new TestDb(path, provider);
    }

    public async ValueTask DisposeAsync()
    {
        await Provider.DisposeAsync();
        foreach (var file in new[] { Path, Path + "-wal", Path + "-shm" })
        {
            File.Delete(file);
        }
    }
}

/// <summary>The real API host against a temp-file database, with test API keys.</summary>
public sealed class ApiFactory : WebApplicationFactory<Program>
{
    public const string TimetablerKey = "timetabler-dev-key";
    public const string StaffKey = "staff-dev-key";

    private readonly string _path = Path.Combine(Path.GetTempPath(), $"timetabling-api-{Guid.NewGuid():N}.db");

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);
        builder.UseEnvironment("Development");
        builder.ConfigureAppConfiguration((_, config) => config.AddInMemoryCollection(new Dictionary<string, string?>
        {
            ["Timetabling:ConnectionString"] = $"Data Source={_path};Pooling=False",
            ["Timetabling:DefaultIterations"] = "600000",
            ["Timetabling:ProgressEvery"] = "50000",
            ["Logging:LogLevel:Default"] = "Warning",
        }));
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

    public static async Task<SolveJob> WaitForAsync(HttpClient client, string jobId)
    {
        for (var attempt = 0; attempt < 300; attempt++)
        {
            var job = await client.GetFromJsonAsync<SolveJob>($"/solves/{jobId}", Json.Options);
            if (job!.Status is "succeeded" or "failed" or "cancelled")
            {
                return job;
            }

            await Task.Delay(100);
        }

        throw new TimeoutException($"job {jobId} did not finish");
    }

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        foreach (var file in new[] { _path, _path + "-wal", _path + "-shm" })
        {
            File.Delete(file);
        }
    }
}
