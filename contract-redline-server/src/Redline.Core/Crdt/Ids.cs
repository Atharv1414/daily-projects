using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace Redline.Core.Crdt;

/// <summary>
/// Identifies one character (or one non-text operation). Counters are contiguous per replica, so a
/// version vector of "highest counter seen" describes exactly which operations a replica holds.
/// </summary>
[JsonConverter(typeof(OpIdJsonConverter))]
public readonly record struct OpId(int Replica, long Counter) : IComparable<OpId>
{
    public int CompareTo(OpId other)
    {
        var byReplica = Replica.CompareTo(other.Replica);
        return byReplica != 0 ? byReplica : Counter.CompareTo(other.Counter);
    }

    public static bool operator <(OpId left, OpId right) => left.CompareTo(right) < 0;

    public static bool operator >(OpId left, OpId right) => left.CompareTo(right) > 0;

    public static bool operator <=(OpId left, OpId right) => left.CompareTo(right) <= 0;

    public static bool operator >=(OpId left, OpId right) => left.CompareTo(right) >= 0;

    public override string ToString() => string.Create(CultureInfo.InvariantCulture, $"{Replica}:{Counter}");

    public static bool TryParse(string? text, out OpId id)
    {
        id = default;
        if (text is null)
        {
            return false;
        }

        var colon = text.IndexOf(':', StringComparison.Ordinal);
        if (colon <= 0
            || !int.TryParse(text.AsSpan(0, colon), NumberStyles.None, CultureInfo.InvariantCulture, out var replica)
            || !long.TryParse(text.AsSpan(colon + 1), NumberStyles.None, CultureInfo.InvariantCulture, out var counter))
        {
            return false;
        }

        id = new OpId(replica, counter);
        return true;
    }
}

/// <summary>Writes ids as the compact string "replica:counter".</summary>
public sealed class OpIdJsonConverter : JsonConverter<OpId>
{
    public override OpId Read(ref Utf8JsonReader reader, Type typeToConvert, JsonSerializerOptions options) =>
        reader.TokenType == JsonTokenType.String && OpId.TryParse(reader.GetString(), out var id)
            ? id
            : throw new JsonException("Expected an id such as \"3:120\".");

    public override void Write(Utf8JsonWriter writer, OpId value, JsonSerializerOptions options)
    {
        ArgumentNullException.ThrowIfNull(writer);
        writer.WriteStringValue(value.ToString());
    }
}

/// <summary>An inclusive range of character ids made by one replica.</summary>
public readonly record struct IdRange(int Replica, long From, long To)
{
    [JsonIgnore]
    public long Length => To - From + 1;
}

/// <summary>Highest contiguous counter seen from each replica.</summary>
public sealed class VersionVector
{
    private readonly SortedDictionary<int, long> _seen = [];

    public VersionVector()
    {
    }

    public VersionVector(IEnumerable<KeyValuePair<int, long>> entries)
    {
        ArgumentNullException.ThrowIfNull(entries);
        foreach (var (replica, counter) in entries)
        {
            Advance(replica, counter);
        }
    }

    public long this[int replica] => _seen.GetValueOrDefault(replica);

    public IReadOnlyDictionary<int, long> Entries => _seen;

    public bool Contains(OpId id) => id.Counter <= this[id.Replica];

    public void Advance(int replica, long counter)
    {
        if (counter > this[replica])
        {
            _seen[replica] = counter;
        }
    }

    public VersionVector Copy() => new(_seen);

    public bool SameAs(VersionVector other)
    {
        ArgumentNullException.ThrowIfNull(other);
        return _seen.SequenceEqual(other._seen);
    }
}
