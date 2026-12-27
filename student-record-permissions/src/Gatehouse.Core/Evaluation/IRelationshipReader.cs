namespace Gatehouse.Core.Evaluation;

public readonly record struct StoredSubject(SubjectRef Subject, DateTimeOffset? ExpiresAt);

public readonly record struct StoredResource(ObjectRef Resource, DateTimeOffset? ExpiresAt);

/// <summary>
/// Relationships frozen at one revision. Every answer within one evaluation comes from the same
/// revision, so a change made half-way through cannot produce a mixture of old and new facts.
/// Expired relationships are returned too: the evaluator decides, because it knows the time asked about.
/// </summary>
public interface IRelationshipReader
{
    /// <summary>The relationship that names <paramref name="subject"/> itself, if there is one.</summary>
    StoredSubject? Find(ObjectRef resource, string relation, SubjectRef subject);

    /// <summary>Subjects of a relation: only sets such as <c>group:x#member</c>, or all of them.</summary>
    IReadOnlyList<StoredSubject> Subjects(ObjectRef resource, string relation, bool setsOnly);

    /// <summary>The same question backwards: which resources name this subject?</summary>
    IReadOnlyList<StoredResource> Resources(SubjectRef subject, string resourceType, string relation);

    IReadOnlyCollection<ObjectRef> ResourcesOfType(string type);
}

/// <summary>Bounds on one evaluation. Going over them is an error, never an "allowed".</summary>
public sealed record EvaluationLimits(int MaxDepth = 64, int MaxReads = 20_000)
{
    public static EvaluationLimits Default { get; } = new();
}

public sealed class EvaluationLimitException(string message) : Exception(message);

/// <summary>Counts reads and refuses to go past the limit.</summary>
internal sealed class ReadBudget(EvaluationLimits limits)
{
    public int Reads { get; private set; }

    public void Spend()
    {
        if (++Reads > limits.MaxReads)
        {
            throw new EvaluationLimitException($"The question needed more than {limits.MaxReads} reads.");
        }
    }

    public void CheckDepth(int depth)
    {
        if (depth > limits.MaxDepth)
        {
            throw new EvaluationLimitException($"The rules or groups are nested more than {limits.MaxDepth} levels deep.");
        }
    }
}
