using System.Globalization;
using System.Text.Json;
using Microsoft.Data.Sqlite;
using Promotions.Core.Catalogues;
using Promotions.Core.Domain;

namespace Promotions.Api.Persistence;

public sealed record PublishedCatalogue(int Version, Catalogue Catalogue);

public sealed record VersionInfo(int Version, string PublishedAt, string PublishedBy, string Note);

/// <summary>Versioned catalogues. Versions never change, so a parsed one can be kept in memory for good.</summary>
public sealed class CatalogueStore(Database database, TimeProvider clock)
{
    private const int MaxCached = 16;
    private readonly Lock _gate = new();
    private readonly Dictionary<int, Catalogue> _cache = [];

    /// <summary>Publishes the demo catalogue if the database is new.</summary>
    public void Seed()
    {
        if (LatestVersion() == 0)
        {
            Publish(DemoCatalogue.Create(), 0, "system", "Demo range and offers");
        }
    }

    public PublishedCatalogue Live()
    {
        var version = LatestVersion();
        return new PublishedCatalogue(version, Get(version));
    }

    public Catalogue Get(int version)
    {
        lock (_gate)
        {
            if (_cache.TryGetValue(version, out var cached))
            {
                return cached;
            }
        }

        using var connection = database.Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT body FROM catalogue_versions WHERE version = $version";
        command.Parameters.AddWithValue("$version", version);
        var body = command.ExecuteScalar() as string
            ?? throw new PromotionException($"There is no catalogue version {version}.");
        var catalogue = JsonSerializer.Deserialize<Catalogue>(body, Json.Options)!;
        lock (_gate)
        {
            if (_cache.Count >= MaxCached)
            {
                _cache.Remove(_cache.Keys.Min());
            }

            _cache[version] = catalogue;
        }

        return catalogue;
    }

    /// <summary>
    /// Publishes a new version if <paramref name="basedOn"/> is still the live one. Returns null when someone else
    /// published first, so two people editing at once cannot silently undo each other.
    /// </summary>
    public int? Publish(Catalogue catalogue, int basedOn, string by, string note)
    {
        using var connection = database.Open();
        using var command = connection.CreateCommand();
        command.CommandText = """
            INSERT INTO catalogue_versions (version, published_at, published_by, note, body)
            SELECT $based_on + 1, $at, $by, $note, $body
            WHERE $based_on = (SELECT COALESCE(MAX(version), 0) FROM catalogue_versions)
            """;
        command.Parameters.AddWithValue("$based_on", basedOn);
        command.Parameters.AddWithValue("$at", clock.GetUtcNow().ToString("O", CultureInfo.InvariantCulture));
        command.Parameters.AddWithValue("$by", by);
        command.Parameters.AddWithValue("$note", note);
        command.Parameters.AddWithValue("$body", JsonSerializer.Serialize(catalogue, Json.Options));
        return command.ExecuteNonQuery() == 1 ? basedOn + 1 : null;
    }

    public IReadOnlyList<VersionInfo> History()
    {
        using var connection = database.Open();
        using var command = connection.CreateCommand();
        command.CommandText = """
            SELECT version, published_at, published_by, note FROM catalogue_versions ORDER BY version DESC LIMIT 50
            """;
        using SqliteDataReader reader = command.ExecuteReader();
        var versions = new List<VersionInfo>();
        while (reader.Read())
        {
            versions.Add(new VersionInfo(reader.GetInt32(0), reader.GetString(1), reader.GetString(2), reader.GetString(3)));
        }

        return versions;
    }

    private int LatestVersion()
    {
        using var connection = database.Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT COALESCE(MAX(version), 0) FROM catalogue_versions";
        return Convert.ToInt32(command.ExecuteScalar(), CultureInfo.InvariantCulture);
    }
}
