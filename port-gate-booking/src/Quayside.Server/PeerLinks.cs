using System.Text.Json.Serialization;
using System.Threading.Channels;
using Quayside.Raft;

namespace Quayside.Server;

[JsonSourceGenerationOptions(PropertyNamingPolicy = JsonKnownNamingPolicy.CamelCase)]
[JsonSerializable(typeof(List<Message>))]
public sealed partial class WireJson : JsonSerializerContext;

/// <summary>
/// Sends messages to the other servers. Each has a short queue, and when it is full the oldest
/// message is dropped: Raft repeats what matters, and a dead server must not slow the living ones.
/// </summary>
public sealed class PeerLinks : BackgroundService
{
    public const string KeyHeader = "X-Cluster-Key";
    private const int QueueLength = 1_024;
    private const int MostPerPost = 64;

    private readonly ServerSettings _settings;
    private readonly HttpClient _http;
    private readonly Dictionary<int, Channel<Message>> _queues = [];

    public PeerLinks(ServerSettings settings)
    {
        ArgumentNullException.ThrowIfNull(settings);
        _settings = settings;
        _http = new HttpClient(new SocketsHttpHandler { ConnectTimeout = TimeSpan.FromMilliseconds(500) })
        {
            Timeout = TimeSpan.FromSeconds(2),
        };
        _http.DefaultRequestHeaders.Add(KeyHeader, settings.ClusterKey);
        foreach (Member member in settings.Members.Where(m => m.Id != settings.Id))
        {
            _queues[member.Id] = Channel.CreateBounded<Message>(
                new BoundedChannelOptions(QueueLength) { FullMode = BoundedChannelFullMode.DropOldest, SingleReader = true });
        }
    }

    public void Send(Envelope envelope) => _queues[envelope.To].Writer.TryWrite(envelope.Message);

    public override void Dispose()
    {
        _http.Dispose();
        base.Dispose();
    }

    protected override Task ExecuteAsync(CancellationToken stoppingToken) =>
        Task.WhenAll(_settings.Members.Where(m => m.Id != _settings.Id).Select(m => PumpAsync(m, stoppingToken)));

    private async Task PumpAsync(Member member, CancellationToken stop)
    {
        var target = new Uri(member.Url, $"/raft/{_settings.Id}");
        ChannelReader<Message> queue = _queues[member.Id].Reader;
        while (await queue.WaitToReadAsync(stop))
        {
            List<Message> batch = [];
            while (batch.Count < MostPerPost && queue.TryRead(out Message? message))
            {
                batch.Add(message);
            }

            try
            {
                using HttpResponseMessage response = await _http.PostAsJsonAsync(target, batch, WireJson.Default.ListMessage, stop);
            }
            catch (Exception e) when (e is HttpRequestException || (e is OperationCanceledException && !stop.IsCancellationRequested))
            {
                // The server is down or slow. The next heartbeat finds out what it missed.
            }
        }
    }
}
