using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Application.Serialization;

/// <summary>Rewrites the JSON of an old event version into the next version, so old events never need editing.</summary>
public interface IEventUpcaster
{
    string EventType { get; }

    int FromVersion { get; }

    JsonObject Upcast(JsonObject payload);
}

/// <summary>An event name or schema version this build does not know how to read.</summary>
public sealed class UnknownEventException(string message) : Exception(message);

/// <summary>
/// Maps domain events to stable names and schema versions. Reading an old version runs the upcaster chain
/// (v1 → v2 → … → current) on the raw JSON before deserialising, so the domain only ever sees the latest shape.
/// </summary>
public sealed class EventSerializer
{
    public static readonly JsonSerializerOptions Json = CreateOptions();

    private readonly Dictionary<Type, (string Name, int Version)> _byType = [];
    private readonly Dictionary<string, (Type Type, int Version)> _byName = new(StringComparer.Ordinal);
    private readonly Dictionary<(string, int), IEventUpcaster> _upcasters = [];

    public EventSerializer(IEnumerable<IEventUpcaster> upcasters)
    {
        ArgumentNullException.ThrowIfNull(upcasters);
        Register<QuoteIssued>("quote-issued", 2);
        Register<QuoteDeclined>("quote-declined", 1);
        Register<PolicyBound>("policy-bound", 1);
        Register<CoverAdjusted>("cover-adjusted", 1);
        Register<ClaimNotified>("claim-notified", 2);
        Register<ClaimSettled>("claim-settled", 1);
        Register<ClaimWithdrawn>("claim-withdrawn", 1);
        Register<PolicyCancelled>("policy-cancelled", 1);
        Register<PolicyRenewed>("policy-renewed", 1);
        foreach (var u in upcasters)
        {
            _upcasters.Add((u.EventType, u.FromVersion), u);
        }

        foreach (var (name, (_, version)) in _byName)
        {
            for (var v = 1; v < version; v++)
            {
                if (!_upcasters.ContainsKey((name, v)))
                {
                    throw new InvalidOperationException($"No upcaster from {name} v{v} to v{v + 1}.");
                }
            }
        }
    }

    public static EventSerializer Default { get; } = new([new QuoteIssuedV1ToV2(), new ClaimNotifiedV1ToV2()]);

    public IReadOnlyCollection<string> EventTypes => _byName.Keys;

    public static JsonSerializerOptions CreateOptions()
    {
        var options = new JsonSerializerOptions(JsonSerializerDefaults.Web);
        options.Converters.Add(new JsonStringEnumConverter());
        return options;
    }

    public EventData Serialize(IPolicyEvent @event)
    {
        ArgumentNullException.ThrowIfNull(@event);
        var (name, version) = _byType.TryGetValue(@event.GetType(), out var entry)
            ? entry
            : throw new UnknownEventException($"{@event.GetType().Name} is not registered.");
        return new EventData(name, version, JsonSerializer.Serialize(@event, @event.GetType(), Json));
    }

    public IPolicyEvent Deserialize(string type, int schemaVersion, string payload)
    {
        if (!_byName.TryGetValue(type, out var entry))
        {
            throw new UnknownEventException($"Unknown event type '{type}'.");
        }

        if (schemaVersion > entry.Version)
        {
            throw new UnknownEventException($"{type} v{schemaVersion} is newer than this build understands (v{entry.Version}).");
        }

        if (schemaVersion < entry.Version)
        {
            var node = JsonNode.Parse(payload)!.AsObject();
            for (var v = schemaVersion; v < entry.Version; v++)
            {
                node = _upcasters[(type, v)].Upcast(node);
            }

            return (IPolicyEvent)node.Deserialize(entry.Type, Json)!;
        }

        return (IPolicyEvent)JsonSerializer.Deserialize(payload, entry.Type, Json)!;
    }

    public IPolicyEvent Deserialize(StoredEvent stored)
    {
        ArgumentNullException.ThrowIfNull(stored);
        return Deserialize(stored.Type, stored.SchemaVersion, stored.Payload);
    }

    private void Register<T>(string name, int version)
        where T : IPolicyEvent
    {
        _byType[typeof(T)] = (name, version);
        _byName[name] = (typeof(T), version);
    }
}
