using System.Diagnostics;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Microsoft.Extensions.Logging;
using Microsoft.Extensions.Options;
using PolicyStore.Application.Serialization;
using PolicyStore.Domain;
using PolicyStore.EventStore;

namespace PolicyStore.Application.Policies;

/// <summary>Who is acting, plus the optional idempotency key and the version the caller last saw.</summary>
public sealed record CommandContext(string Actor, string? IdempotencyKey = null, int? ExpectedVersion = null, string? CorrelationId = null);

public sealed record CommandResult(Guid PolicyId, int Version, long Position, bool Duplicate, IReadOnlyList<IPolicyEvent> Events, PolicyState State);

public sealed record LoadedPolicy(Guid PolicyId, PolicyState State, int Version, bool FromSnapshot);

/// <summary>
/// Loads a policy (snapshot + newer events), asks the pure decider for new events and appends them with an
/// optimistic-concurrency check. A lost race is retried by re-loading and re-deciding, unless the caller
/// pinned a version with If-Match, in which case the conflict goes back to them.
/// </summary>
public sealed partial class PolicyService(
    SqliteEventStore store,
    EventSerializer serializer,
    TimeProvider clock,
    IOptions<PolicyStoreOptions> options,
    ILogger<PolicyService> logger)
{
    public const int SnapshotSchemaVersion = 1;

    public static string StreamId(Guid policyId) => $"policy-{policyId:N}";

    public static Guid PolicyIdFromStream(string streamId)
    {
        ArgumentNullException.ThrowIfNull(streamId);
        return Guid.ParseExact(streamId["policy-".Length..], "N");
    }

    /// <summary>Quotes create a new stream. With an idempotency key the id is derived from it, so a retry finds the same policy.</summary>
    public Task<CommandResult> QuoteAsync(QuotePolicy command, CommandContext context, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(context);
        var id = context.IdempotencyKey is null ? Guid.NewGuid() : DeterministicId(context.IdempotencyKey);
        return ExecuteAsync(id, command, context, ct);
    }

    public async Task<CommandResult> ExecuteAsync(Guid policyId, IPolicyCommand command, CommandContext context, CancellationToken ct = default)
    {
        ArgumentNullException.ThrowIfNull(command);
        ArgumentNullException.ThrowIfNull(context);
        var streamId = StreamId(policyId);

        if (context.IdempotencyKey is not null && await store.FindCommandAsync(context.IdempotencyKey, ct).ConfigureAwait(false) is { } earlier)
        {
            if (!string.Equals(earlier.StreamId, streamId, StringComparison.Ordinal))
            {
                throw new IdempotencyKeyReusedException(context.IdempotencyKey);
            }

            return await ReplayResultAsync(policyId, earlier.Result, ct).ConfigureAwait(false);
        }

        var maxAttempts = context.ExpectedVersion is null ? Math.Max(1, options.Value.MaxConcurrencyRetries) : 1;
        for (var attempt = 1; ; attempt++)
        {
            var loaded = await LoadAsync(policyId, ct: ct).ConfigureAwait(false);
            if (loaded.Version == 0 && command is not QuotePolicy)
            {
                throw new PolicyNotFoundException(policyId);
            }

            if (context.ExpectedVersion is { } pinned && pinned != loaded.Version)
            {
                throw new ConcurrencyException(streamId, pinned, loaded.Version);
            }

            var events = PolicyDecider.Decide(loaded.State, command, new DecisionContext(policyId, clock.GetUtcNow(), RateTable.Current));
            var metadata = new EventMetadata(context.IdempotencyKey, context.CorrelationId ?? Activity.Current?.TraceId.ToString(), context.Actor, command.GetType().Name);
            try
            {
                var result = await store.AppendAsync(streamId, loaded.Version, [.. events.Select(serializer.Serialize)], metadata, ct).ConfigureAwait(false);
                var state = events.Aggregate(loaded.State, (s, e) => s.Evolve(e));
                await MaybeSnapshotAsync(streamId, loaded.Version, result.NewVersion, state, ct).ConfigureAwait(false);
                LogCommand(logger, command.GetType().Name, streamId, result.NewVersion, context.Actor);
                return new CommandResult(policyId, result.NewVersion, result.LastPosition, result.Duplicate, events, state);
            }
            catch (ConcurrencyException ex) when (attempt < maxAttempts)
            {
                LogRetry(logger, streamId, ex.Expected, ex.Actual, attempt);
            }
        }
    }

    /// <summary>
    /// Rebuilds a policy. With <paramref name="recordedUpTo"/> only events recorded by then are used ("what did we
    /// know at 3pm on the 4th?"), and snapshots are skipped because they may include later events.
    /// </summary>
    public async Task<LoadedPolicy> LoadAsync(Guid policyId, DateTimeOffset? recordedUpTo = null, bool useSnapshot = true, CancellationToken ct = default)
    {
        var streamId = StreamId(policyId);
        var state = PolicyState.Empty;
        var version = 0;
        var fromSnapshot = false;
        if (recordedUpTo is null && useSnapshot && options.Value.SnapshotEvery > 0
            && await store.LoadSnapshotAsync(streamId, ct).ConfigureAwait(false) is { SchemaVersion: SnapshotSchemaVersion } snapshot)
        {
            state = JsonSerializer.Deserialize<PolicyState>(snapshot.State, EventSerializer.Json)!;
            version = snapshot.Version;
            fromSnapshot = true;
        }

        await foreach (var stored in store.ReadStreamAsync(streamId, version, recordedUpTo, ct).ConfigureAwait(false))
        {
            state = state.Evolve(serializer.Deserialize(stored));
            version = stored.Version;
        }

        return new LoadedPolicy(policyId, state, version, fromSnapshot);
    }

    private async Task MaybeSnapshotAsync(string streamId, int before, int after, PolicyState state, CancellationToken ct)
    {
        var every = options.Value.SnapshotEvery;
        if (every <= 0 || before / every == after / every)
        {
            return;
        }

        var json = JsonSerializer.Serialize(state, EventSerializer.Json);
        await store.SaveSnapshotAsync(new Snapshot(streamId, after, SnapshotSchemaVersion, json, clock.GetUtcNow()), ct).ConfigureAwait(false);
    }

    private async Task<CommandResult> ReplayResultAsync(Guid policyId, AppendResult earlier, CancellationToken ct)
    {
        var events = new List<IPolicyEvent>();
        var state = PolicyState.Empty;
        await foreach (var stored in store.ReadStreamAsync(StreamId(policyId), 0, null, ct).ConfigureAwait(false))
        {
            if (stored.Version > earlier.NewVersion)
            {
                break;
            }

            var e = serializer.Deserialize(stored);
            state = state.Evolve(e);
            if (stored.Version >= earlier.FirstVersion)
            {
                events.Add(e);
            }
        }

        return new CommandResult(policyId, earlier.NewVersion, earlier.LastPosition, Duplicate: true, events, state);
    }

    private static Guid DeterministicId(string key)
    {
        var hash = SHA256.HashData(Encoding.UTF8.GetBytes("quote:" + key));
        return new Guid(hash.AsSpan(0, 16));
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "{Command} on {Stream} -> v{Version} by {Actor}")]
    private static partial void LogCommand(ILogger logger, string command, string stream, int version, string actor);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Concurrency conflict on {Stream} (expected v{Expected}, found v{Actual}); retry {Attempt}")]
    private static partial void LogRetry(ILogger logger, string stream, int expected, int actual, int attempt);
}
