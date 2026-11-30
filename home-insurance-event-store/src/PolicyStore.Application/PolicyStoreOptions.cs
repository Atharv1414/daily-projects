namespace PolicyStore.Application;

public sealed class PolicyStoreOptions
{
    public const string Section = "PolicyStore";

    /// <summary>Save a snapshot each time a stream crosses a multiple of this many events. 0 turns snapshots off.</summary>
    public int SnapshotEvery { get; set; } = 20;

    /// <summary>How often a command is re-decided after losing a race to another writer.</summary>
    public int MaxConcurrencyRetries { get; set; } = 3;

    public int ProjectionBatchSize { get; set; } = 500;

    public TimeSpan ProjectionPollInterval { get; set; } = TimeSpan.FromSeconds(2);

    /// <summary>How long a read with a minimum position waits for projections before answering 202.</summary>
    public TimeSpan ReadYourWritesTimeout { get; set; } = TimeSpan.FromSeconds(3);
}
