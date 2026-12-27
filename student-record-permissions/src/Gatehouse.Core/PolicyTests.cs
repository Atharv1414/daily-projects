using System.Globalization;
using Gatehouse.Core.Evaluation;
using Gatehouse.Core.Schemas;

namespace Gatehouse.Core;

public sealed record PolicyExpectation(int Line, string Scenario, bool Allowed, ObjectRef Subject, string Permission, ObjectRef Resource);

public sealed record PolicyResult(PolicyExpectation Expectation, bool Passed);

/// <summary>
/// Example cases for a rule book, in plain lines a safeguarding lead can read:
/// <code>
/// now 2026-10-05
/// scenario A tutor
/// given student:s1#tutor@user:amira until 2027-07-20
/// allow user:amira view_profile student:s1
/// deny user:ben view_profile student:s1
/// </code>
/// Each scenario starts with no relationships.
/// </summary>
public sealed class PolicyTests
{
    private readonly List<(PolicyExpectation Expectation, List<Relationship> Given)> _cases = [];
    private DateTimeOffset _now;

    public static PolicyTests Parse(string text)
    {
        var tests = new PolicyTests();
        var given = new List<Relationship>();
        var scenario = "unnamed";
        var number = 0;
        foreach (var raw in text.Split('\n'))
        {
            number++;
            var line = raw.Split("//")[0].Trim();
            if (line.Length == 0)
            {
                continue;
            }

            var words = line.Split(' ', StringSplitOptions.RemoveEmptyEntries);
            try
            {
                switch (words)
                {
                    case ["now", var date]:
                        tests._now = Date(date);
                        break;
                    case ["scenario", ..]:
                        scenario = line["scenario".Length..].Trim();
                        given = [];
                        break;
                    case ["given", var fact]:
                        given.Add(Relationship.Parse(fact));
                        break;
                    case ["given", var fact, "until", var date]:
                        given.Add(Relationship.Parse(fact, Date(date)));
                        break;
                    case ["allow" or "deny", var subject, var permission, var resource]:
                        var expectation = new PolicyExpectation(
                            number, scenario, words[0] == "allow", ObjectRef.Parse(subject), permission, ObjectRef.Parse(resource));
                        tests._cases.Add((expectation, given));
                        break;
                    default:
                        throw new FormatException($"cannot read '{line}'.");
                }
            }
            catch (FormatException error)
            {
                throw new FormatException($"line {number}: {error.Message}", error);
            }
        }

        return tests;
    }

    public IReadOnlyList<PolicyResult> Run(Schema schema) =>
        [.. _cases.Select(c =>
        {
            foreach (var fact in c.Given)
            {
                if (schema.Reject(fact) is { } problem)
                {
                    throw new FormatException($"scenario '{c.Expectation.Scenario}': {fact}: {problem}");
                }
            }

            var checker = new PermissionChecker(schema, new MemoryRelationships(c.Given), c.Expectation.Subject, _now);
            return new PolicyResult(c.Expectation, checker.Check(c.Expectation.Resource, c.Expectation.Permission).Allowed == c.Expectation.Allowed);
        }),];

    private static DateTimeOffset Date(string text) =>
        DateTimeOffset.Parse(text, CultureInfo.InvariantCulture, DateTimeStyles.AssumeUniversal);
}
