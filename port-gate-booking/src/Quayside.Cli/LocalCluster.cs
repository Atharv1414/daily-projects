using System.Net;
using System.Net.Http.Json;
using System.Net.Sockets;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.Extensions.Logging;
using Quayside.Server;

namespace Quayside.Cli;

/// <summary>Several real servers in one process, talking over real sockets, with files in a temporary folder.</summary>
public sealed class LocalCluster : IAsyncDisposable
{
    public const string Haulier = "local-haulier";
    public const string OtherHaulier = "local-haulier-2";
    public const string Gate = "local-gate";
    public const string Planner = "local-planner";

    public static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    {
        Converters = { new JsonStringEnumConverter(JsonNamingPolicy.CamelCase) },
    };

    private readonly string _folder = Directory.CreateTempSubdirectory("quayside-").FullName;
    private readonly Dictionary<int, WebApplication> _running = [];
    private readonly HttpClient _http = new(new SocketsHttpHandler { MaxConnectionsPerServer = 256 }) { Timeout = TimeSpan.FromSeconds(5) };
    private readonly int _snapshotEvery;

    private LocalCluster(int servers, int snapshotEvery)
    {
        _snapshotEvery = snapshotEvery;
        Members = [.. FreePorts(servers).Select((port, i) => new Member { Id = i + 1, Url = new Uri($"http://127.0.0.1:{port}") })];
    }

    public IReadOnlyList<Member> Members { get; }

    public IEnumerable<int> Running => _running.Keys;

    public static async Task<LocalCluster> StartAsync(int servers = 3, int snapshotEvery = 10_000)
    {
        var cluster = new LocalCluster(servers, snapshotEvery);
        foreach (Member member in cluster.Members)
        {
            await cluster.StartAsync(member.Id);
        }

        await cluster.LeaderAsync();
        return cluster;
    }

    public async Task StartAsync(int id)
    {
        WebApplicationBuilder builder = WebApplication.CreateSlimBuilder();
        builder.Logging.ClearProviders();
        builder.WebHost.UseUrls(Url(id).ToString());
        WebApplication app = GateServer.Build(builder, new ServerSettings
        {
            Id = id,
            Members = Members,
            DataFolder = Path.Combine(_folder, $"server-{id}"),
            ClusterKey = "a-key-for-this-machine",
            SnapshotEvery = _snapshotEvery,
            ApiKeys =
            [
                new ApiKey { Key = Haulier, Name = "Marram Haulage", Access = Access.Haulier },
                new ApiKey { Key = OtherHaulier, Name = "Dunlin Freight", Access = Access.Haulier },
                new ApiKey { Key = Gate, Name = "Barrier 1", Access = Access.Gate },
                new ApiKey { Key = Planner, Name = "Yard planner", Access = Access.Planner },
            ],
        });
        await app.StartAsync();
        _running[id] = app;
    }

    /// <summary>Stops a server at once. The others are not told.</summary>
    public async Task KillAsync(int id)
    {
        if (_running.Remove(id, out WebApplication? app))
        {
            using var now = new CancellationTokenSource(TimeSpan.Zero);
            await app.StopAsync(now.Token);
            await app.DisposeAsync();
        }
    }

    public async Task<ServerStatus?> StatusAsync(int id)
    {
        try
        {
            return await _http.GetFromJsonAsync<ServerStatus>(new Uri(Url(id), "/health"), Json);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException)
        {
            return null;
        }
    }

    /// <summary>Waits until a majority follows the same leader.</summary>
    public async Task<int> LeaderAsync()
    {
        for (int i = 0; i < 1_000; i++)
        {
            ServerStatus?[] all = await Task.WhenAll(_running.Keys.Select(StatusAsync));
            IGrouping<int?, ServerStatus?>? most = all.Where(s => s?.Leader is not null).GroupBy(s => s!.Leader).MaxBy(g => g.Count());
            if (most?.Count() > Members.Count / 2 && _running.ContainsKey(most.Key!.Value))
            {
                return most.Key.Value;
            }

            await Task.Delay(10);
        }

        throw new TimeoutException("No leader after ten seconds.");
    }

    /// <summary>
    /// What a careful client does: follow the redirect to the leader, and if there is no clear answer,
    /// send the same request with the same key to another server.
    /// </summary>
    public async Task<HttpResponseMessage> SendAsync(HttpMethod method, string path, string key, object? body = null, string? repeatKey = null, int? to = null)
    {
        int[] order = [.. _running.Keys];
        for (int attempt = 0; attempt < 400; attempt++)
        {
            int id = to ?? order[attempt % order.Length];
            using var request = new HttpRequestMessage(method, new Uri(Url(id), path));
            request.Headers.Add("X-Api-Key", key);
            if (repeatKey is not null)
            {
                request.Headers.Add("Idempotency-Key", repeatKey);
            }

            if (body is not null)
            {
                request.Content = JsonContent.Create(body, options: Json);
            }

            try
            {
                HttpResponseMessage response = await _http.SendAsync(request);
                if (response.StatusCode is not (HttpStatusCode.ServiceUnavailable or HttpStatusCode.GatewayTimeout))
                {
                    return response;
                }

                response.Dispose();
            }
            catch (Exception e) when (e is HttpRequestException or TaskCanceledException)
            {
                // Either the server is down or it pointed at a leader that is.
            }

            await Task.Delay(10);
        }

        throw new TimeoutException($"{method} {path} had no answer.");
    }

    public async Task OpenSlotAsync(DateTimeOffset slot, int lorries)
    {
        using HttpResponseMessage response = await SendAsync(HttpMethod.Put, $"/slots/{slot:yyyy-MM-ddTHH:mm:ssZ}", Planner, new CapacityRequest(lorries));
        response.EnsureSuccessStatusCode();
    }

    public Task<HttpResponseMessage> BookAsync(DateTimeOffset slot, string container, string repeatKey, string key = Haulier, int? to = null) =>
        SendAsync(HttpMethod.Post, "/bookings", key, new BookRequest(container, "AB12 CDE", slot), repeatKey, to);

    public static DateTimeOffset Tomorrow(int hour) => new(DateTime.UtcNow.Date.AddDays(1).AddHours(hour), TimeSpan.Zero);

    public async ValueTask DisposeAsync()
    {
        foreach (int id in _running.Keys.ToList())
        {
            await KillAsync(id);
        }

        _http.Dispose();
        Directory.Delete(_folder, recursive: true);
    }

    private Uri Url(int id) => Members.First(m => m.Id == id).Url;

    private static List<int> FreePorts(int count)
    {
        List<TcpListener> listeners = [];
        for (int i = 0; i < count; i++)
        {
            var listener = new TcpListener(IPAddress.Loopback, 0);
            listener.Start();
            listeners.Add(listener);
        }

        List<int> ports = [.. listeners.Select(l => ((IPEndPoint)l.LocalEndpoint).Port)];
        listeners.ForEach(l => l.Dispose());
        return ports;
    }
}
