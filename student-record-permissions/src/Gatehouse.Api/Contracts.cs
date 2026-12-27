using Gatehouse.Core.Evaluation;
using Gatehouse.Storage;

namespace Gatehouse.Api;

/// <summary>How fresh the answer must be. Leave it out for the fastest answer, at most a few seconds old.</summary>
public sealed record FreshnessDto(string? AtLeast = null, bool Latest = false, DateTimeOffset? AsOf = null)
{
    public Freshness ToModel() => new(AtLeast, Latest, AsOf);
}

public sealed record CheckDto(string Subject, string Permission, string Resource, FreshnessDto? Freshness = null);

public sealed record CheckResultDto(bool Allowed, string Token);

public sealed record QuestionDto(string Subject, string Permission, string Resource)
{
    public Question ToModel() => new(Parse.Object(Subject), Permission, Parse.Object(Resource));
}

public sealed record BulkCheckDto(IReadOnlyList<QuestionDto> Questions, FreshnessDto? Freshness = null);

public sealed record BulkCheckResultDto(IReadOnlyList<bool> Allowed, string Token);

public sealed record ReasonDto(string Step, bool Holds, IReadOnlyList<ReasonDto> Because)
{
    public static ReasonDto From(Reason reason) => new(reason.Text, reason.Allowed, [.. reason.Because.Select(From)]);
}

public sealed record ExplainResultDto(bool Allowed, ReasonDto Reason, DateTimeOffset? ValidUntil, int Reads, string Token);

public sealed record ListResultDto(IReadOnlyList<string> Items, int Total, string? Next, string Token);

public sealed record ChangeDto(string Action, string Relationship, DateTimeOffset? Until = null)
{
    public Change ToModel() => new(
        Action switch
        {
            "put" => ChangeKind.Put,
            "create" => ChangeKind.Create,
            "remove" => ChangeKind.Remove,
            _ => throw new InvalidRequestException($"Unknown action '{Action}'. Use put, create or remove."),
        },
        Parse.Fact(Relationship, Until));
}

public sealed record PreconditionDto(string Relationship, bool MustExist)
{
    public Precondition ToModel() => new(Parse.Fact(Relationship, null), MustExist);
}

public sealed record WriteDto(IReadOnlyList<ChangeDto> Changes, IReadOnlyList<PreconditionDto>? Preconditions = null, string? Reason = null);

public sealed record TokenDto(string Token);

public sealed record SchemaDto(string Rules, string Token);

public sealed record SchemaProposalDto(string Rules, string? ApprovalCode = null, string? Reason = null);

public sealed record ImpactDto(int Gained, int Lost, IReadOnlyDictionary<string, int> GainedBy, IReadOnlyList<string> GainedSample, IReadOnlyList<string> LostSample, string ApprovalCode)
{
    private const int SampleSize = 20;

    public static ImpactDto From(Impact impact, string code) => new(
        impact.Gained.Count,
        impact.Lost.Count,
        impact.Gained.GroupBy(c => c.Permission).ToDictionary(g => g.Key, g => g.Count()),
        [.. impact.Gained.Take(SampleSize).Select(c => c.ToString())],
        [.. impact.Lost.Take(SampleSize).Select(c => c.ToString())],
        code);
}

public sealed record WatchEventDto(string Token, DateTimeOffset At, string Actor, string? Reason, IReadOnlyList<string> Added, IReadOnlyList<string> Removed);

internal static class Parse
{
    public static ObjectRef Object(string? text) =>
        ObjectRef.TryParse(text, out var value) ? value : throw new InvalidRequestException($"'{text}' is not a valid reference. Expected type:id.");

    public static Relationship Fact(string? text, DateTimeOffset? until)
    {
        try
        {
            return Relationship.Parse(text ?? "", until);
        }
        catch (FormatException error)
        {
            throw new InvalidRequestException(error.Message);
        }
    }
}
