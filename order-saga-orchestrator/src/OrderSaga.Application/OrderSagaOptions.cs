using System.ComponentModel.DataAnnotations;

namespace OrderSaga.Application;

public sealed class OrderSagaOptions
{
    public const string Section = "OrderSaga";

    [Required]
    public string ConnectionString { get; set; } = "Data Source=ordersaga.db";

    /// <summary>How long a worker owns a saga it claimed. A worker that dies loses its sagas after this long.</summary>
    [Range(1, 3600)]
    public int LeaseSeconds { get; set; } = 30;

    /// <summary>Concurrent claim-execute loops in the background worker.</summary>
    [Range(1, 64)]
    public int WorkerCount { get; set; } = 4;

    /// <summary>Sagas one loop claims per round trip.</summary>
    [Range(1, 500)]
    public int ClaimBatchSize { get; set; } = 16;

    /// <summary>Idle wait when no saga is due.</summary>
    [Range(1, 60_000)]
    public int PollIntervalMs { get; set; } = 100;

    public bool SeedCatalogue { get; set; } = true;
}

/// <summary>Expected failures the API turns into problem details.</summary>
public enum ErrorKind
{
    NotFound,
    Conflict,
    Invalid,
}

public sealed class OrderSagaException(ErrorKind kind, string message) : Exception(message)
{
    public ErrorKind Kind { get; } = kind;
}

public sealed class ValidationException(string message, IReadOnlyDictionary<string, string[]> errors) : Exception(message)
{
    public IReadOnlyDictionary<string, string[]> Errors { get; } = errors;
}
