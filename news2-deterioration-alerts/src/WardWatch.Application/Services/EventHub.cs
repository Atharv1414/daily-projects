using System.Collections.Concurrent;
using System.Threading.Channels;
using Microsoft.Extensions.Options;
using WardWatch.Domain;

namespace WardWatch.Application.Services;

/// <summary>
/// Fan-out of ward events to live screens. Each subscriber gets its own bounded channel that drops its oldest event
/// when full: a frozen nurses'-station screen must never slow down scoring for everyone else. A screen that misses
/// events re-reads the board, which is always the truth.
/// </summary>
public sealed class EventHub(IOptions<WardWatchOptions> options)
{
    private readonly ConcurrentDictionary<Guid, (string Ward, Channel<WardEvent> Channel)> _subscribers = new();
    private long _dropped;

    public int Subscribers => _subscribers.Count;

    public long Dropped => Interlocked.Read(ref _dropped);

    public Subscription Subscribe(string ward)
    {
        var id = Guid.NewGuid();
        var channel = Channel.CreateBounded<WardEvent>(
            new BoundedChannelOptions(options.Value.StreamBufferPerSubscriber) { FullMode = BoundedChannelFullMode.DropOldest, SingleReader = true },
            _ => Interlocked.Increment(ref _dropped));
        _subscribers[id] = (ward, channel);
        return new Subscription(channel.Reader, () =>
        {
            if (_subscribers.TryRemove(id, out var s))
            {
                s.Channel.Writer.TryComplete();
            }
        });
    }

    public void Publish(IEnumerable<WardEvent> events)
    {
        ArgumentNullException.ThrowIfNull(events);
        foreach (var e in events)
        {
            foreach (var (_, (ward, channel)) in _subscribers)
            {
                if (ward == e.Ward)
                {
                    channel.Writer.TryWrite(e);
                }
            }
        }
    }

    public sealed class Subscription(ChannelReader<WardEvent> reader, Action unsubscribe) : IDisposable
    {
        public ChannelReader<WardEvent> Reader { get; } = reader;

        public void Dispose() => unsubscribe();
    }
}
