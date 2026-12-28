namespace Quayside.Server;

public sealed record Member
{
    public int Id { get; init; }

    public Uri Url { get; init; } = new("http://localhost");
}

public enum Access
{
    Haulier,
    Gate,
    Planner,
}

public sealed record ApiKey
{
    public string Key { get; init; } = "";

    public string Name { get; init; } = "";

    public Access Access { get; init; }
}

/// <summary>Read from the "Gate" section of the settings, so environment variables such as Gate__Id work.</summary>
public sealed record ServerSettings
{
    public int Id { get; init; }

    public IReadOnlyList<Member> Members { get; init; } = [];

    public string DataFolder { get; init; } = "data";

    /// <summary>Shared by the servers. Without it, anybody on the network could cast a vote.</summary>
    public string ClusterKey { get; init; } = "";

    public IReadOnlyList<ApiKey> ApiKeys { get; init; } = [];

    public int TickMilliseconds { get; init; } = 20;

    public int SnapshotEvery { get; init; } = 10_000;

    public int AnswerWithinMilliseconds { get; init; } = 3_000;

    public ServerSettings Checked()
    {
        List<string> problems = [];
        if (Members.All(m => m.Id != Id))
        {
            problems.Add($"Gate:Members has no server with Gate:Id {Id}.");
        }

        if (Members.DistinctBy(m => m.Id).Count() != Members.Count)
        {
            problems.Add("Two entries in Gate:Members have the same Id.");
        }

        if (ClusterKey.Length < 16)
        {
            problems.Add("Gate:ClusterKey must have at least 16 characters.");
        }

        if (ApiKeys.Any(k => k.Key.Length < 8 || string.IsNullOrWhiteSpace(k.Name)))
        {
            problems.Add("Every entry in Gate:ApiKeys needs a Name and a Key of at least 8 characters.");
        }

        if (TickMilliseconds < 1 || SnapshotEvery < 1 || AnswerWithinMilliseconds < 1)
        {
            problems.Add("Gate timings must be positive.");
        }

        return problems.Count == 0 ? this : throw new InvalidOperationException(string.Join(' ', problems));
    }
}
