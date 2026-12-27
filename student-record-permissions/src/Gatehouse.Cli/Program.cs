using System.Globalization;
using Gatehouse.Cli;
using Gatehouse.Core.Schemas;

CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
try
{
    switch (args)
    {
        case ["test", var rules, var tests]:
            return TestPolicy(rules, tests);
        case ["demo", .. var rest]:
            return Demo.Run(Rules(), Size(rest, 12_000));
        case ["bench", .. var rest]:
            return Benchmark.Run(Rules(), Size(rest, 12_000));
        default:
            Console.Error.WriteLine("""
                gatehouse test <rules> <examples>   check a rule book against its example cases
                gatehouse demo [students]           a day at a college group, in a temporary database
                gatehouse bench [students]          measure speed
                """);
            return 2;
    }
}
catch (Exception error) when (error is SchemaException or FormatException or IOException)
{
    Console.Error.WriteLine(error.Message);
    return 1;
}

static int Size(string[] rest, int fallback) =>
    rest.Length > 0 ? int.Parse(rest[0], NumberStyles.None, CultureInfo.InvariantCulture) : fallback;

// Works from the project folder and from the build output.
static string Rules() => File.ReadAllText(
    File.Exists("policy/college.gate") ? "policy/college.gate" : Path.Combine(AppContext.BaseDirectory, "policy", "college.gate"));

static int TestPolicy(string rules, string tests)
{
    var results = PolicyTests.Parse(File.ReadAllText(tests)).Run(Schema.Compile(File.ReadAllText(rules)));
    foreach (var scenario in results.GroupBy(r => r.Expectation.Scenario))
    {
        Console.WriteLine($"{(scenario.All(r => r.Passed) ? "ok  " : "FAIL")}  {scenario.Key}");
        foreach (var (expected, _) in scenario.Where(r => !r.Passed))
        {
            Console.WriteLine($"      line {expected.Line}: expected {(expected.Allowed ? "allow" : "deny")} {expected.Subject} {expected.Permission} {expected.Resource}");
        }
    }

    var failed = results.Count(r => !r.Passed);
    Console.WriteLine($"{results.Count - failed} of {results.Count} cases pass");
    return failed == 0 ? 0 : 1;
}
