using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using Timetabling.Application.Persistence;
using Timetabling.Domain;

namespace Timetabling.Application.Services;

/// <summary>Registers a school's timetabling data. The data is validated (references and counting bounds) before
/// it is stored, and fingerprinted so every timetable can say exactly which data it was solved against.</summary>
public sealed partial class SchoolService(TimetableStore store, TimeProvider clock)
{
    public async Task<(SchoolSummary School, bool Created)> PutAsync(string id, Problem problem, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(problem);
        if (!IdPattern().IsMatch(id))
        {
            throw new ValidationException("Invalid school id.", ["id must be 2-40 lowercase letters, digits or hyphens"]);
        }

        var errors = ProblemValidator.Validate(problem);
        if (errors.Count > 0)
        {
            throw new ValidationException($"The timetabling data has {errors.Count} problem(s).", errors);
        }

        return await store.UpsertSchoolAsync(id, problem, Fingerprint(problem), clock.GetUtcNow(), ct);
    }

    public async Task<(SchoolSummary Summary, Problem Problem)> GetAsync(string id, CancellationToken ct) =>
        await store.GetSchoolAsync(id, ct) ?? throw new NotFoundException($"School {id} not found.");

    /// <summary>SHA-256 of the canonical JSON: identical data always gives the same fingerprint.</summary>
    public static string Fingerprint(Problem problem) =>
        Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(Json.Serialize(problem))));

    [GeneratedRegex("^[a-z0-9][a-z0-9-]{1,39}$")]
    private static partial Regex IdPattern();
}
