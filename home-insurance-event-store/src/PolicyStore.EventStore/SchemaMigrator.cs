using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.Extensions.Logging;

namespace PolicyStore.EventStore;

public sealed record Migration(int Version, string Name, string Sql)
{
    public string Checksum => Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(Sql.ReplaceLineEndings("\n"))));
}

/// <summary>A migration that already ran has been edited since, so the database and the code disagree.</summary>
public sealed class MigrationDriftException(string message) : Exception(message);

/// <summary>
/// Applies the numbered SQL scripts embedded in this assembly, each in its own transaction, and records a
/// checksum so an edited script that already ran is caught instead of silently ignored.
/// </summary>
public sealed partial class SchemaMigrator(SqliteDatabase database, ILogger<SchemaMigrator> logger)
{
    public static IReadOnlyList<Migration> Embedded()
    {
        var assembly = typeof(SchemaMigrator).Assembly;
        return [.. assembly.GetManifestResourceNames()
            .Select(name => (name, match: MigrationName().Match(name)))
            .Where(x => x.match.Success)
            .Select(x => new Migration(int.Parse(x.match.Groups[1].Value, System.Globalization.CultureInfo.InvariantCulture), x.match.Groups[2].Value, Read(assembly, x.name)))
            .OrderBy(m => m.Version)];
    }

    public async Task<int> MigrateAsync(CancellationToken ct = default) => await MigrateAsync(Embedded(), ct).ConfigureAwait(false);

    public async Task<int> MigrateAsync(IReadOnlyList<Migration> migrations, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(migrations);
        await using var connection = await database.OpenAsync(ct).ConfigureAwait(false);
        await using (var create = connection.Command(
            "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)"))
        {
            await create.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
        }

        var applied = new Dictionary<int, string>();
        await using (var read = connection.Command("SELECT version, checksum FROM schema_migrations"))
        await using (var reader = await read.ExecuteReaderAsync(ct).ConfigureAwait(false))
        {
            while (await reader.ReadAsync(ct).ConfigureAwait(false))
            {
                applied[reader.GetInt32(0)] = reader.GetString(1);
            }
        }

        var count = 0;
        foreach (var migration in migrations)
        {
            if (applied.TryGetValue(migration.Version, out var checksum))
            {
                if (!string.Equals(checksum, migration.Checksum, StringComparison.Ordinal))
                {
                    throw new MigrationDriftException($"Migration V{migration.Version:000} ({migration.Name}) was changed after it was applied.");
                }

                continue;
            }

            await using var tx = connection.BeginTransaction(deferred: false);
            await using (var run = connection.Command(migration.Sql, tx))
            {
                await run.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
            }

            await using (var record = connection.Command("INSERT INTO schema_migrations VALUES ($v, $n, $c, $t)", tx)
                .With("$v", migration.Version).With("$n", migration.Name).With("$c", migration.Checksum).With("$t", Iso.Write(DateTimeOffset.UtcNow)))
            {
                await record.ExecuteNonQueryAsync(ct).ConfigureAwait(false);
            }

            await tx.CommitAsync(ct).ConfigureAwait(false);
            LogApplied(logger, migration.Version, migration.Name);
            count++;
        }

        return count;
    }

    private static string Read(Assembly assembly, string name)
    {
        using var stream = assembly.GetManifestResourceStream(name)!;
        using var reader = new StreamReader(stream);
        return reader.ReadToEnd();
    }

    [GeneratedRegex(@"\.V(\d{3})__(\w+)\.sql$", RegexOptions.CultureInvariant)]
    private static partial Regex MigrationName();

    [LoggerMessage(Level = LogLevel.Information, Message = "Applied migration V{Version:000} {Name}")]
    private static partial void LogApplied(ILogger logger, int version, string name);
}
