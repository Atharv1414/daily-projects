namespace PolicyStore.Application;

public sealed class PolicyNotFoundException(Guid policyId) : Exception($"Policy {policyId:N} was not found.")
{
    public Guid PolicyId { get; } = policyId;
}

public sealed class InputValidationException(IReadOnlyDictionary<string, string[]> errors)
    : Exception("One or more fields are invalid.")
{
    public IReadOnlyDictionary<string, string[]> Errors { get; } = errors;
}
