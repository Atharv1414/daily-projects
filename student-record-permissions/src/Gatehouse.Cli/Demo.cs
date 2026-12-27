using Gatehouse.Core.Evaluation;
using Gatehouse.Core.Schemas;
using Gatehouse.Storage;

namespace Gatehouse.Cli;

internal static class Demo
{
    public static int Run(string rules, int students)
    {
        using var box = new Sandbox(rules, students);
        var student = ObjectRef.Parse("student:northmoor-s00007");
        Console.WriteLine($"{box.College.Students.Count:N0} students, {box.Facts:N0} relationships\n");

        Heading($"Who can read the safeguarding notes of {student}?");
        foreach (var person in box.Service.WhoCan("view_safeguarding", student, Freshness.Now).Subjects)
        {
            Console.WriteLine($"  {person}");
        }

        Heading("Why not the deputy safeguarding lead?");
        Print(box.Service.Explain(new Question(ObjectRef.Parse("user:northmoor-deputy-dsl"), "view_safeguarding", student), Freshness.Now).Decision.Reason!);

        Heading("A tutor is taken off the student. A second later, a note about that tutor is written");
        var tutor = box.Store.Load(box.Store.Head().Revision).Subjects(student, "tutor", false)[0].Subject;
        var question = new Question(tutor.Target, "view_attendance", student);
        var fact = new Relationship(student, "tutor", tutor);
        box.Service.Check([question], Freshness.Now);
        var token = box.Service.TokenFor(box.Store.Write(new WriteRequest("hr", [new Change(ChangeKind.Remove, fact)], Reason: "complaint")));
        box.Clock.Now += TimeSpan.FromSeconds(1);
        Console.WriteLine($"  asked without the token: {Word(box.Service.Check([question], Freshness.Any).Allowed[0])}   (up to 5 seconds old)");
        Console.WriteLine($"  asked with the token:    {Word(box.Service.Check([question], new Freshness(AtLeast: token)).Allowed[0])}");
        Console.WriteLine($"  as of yesterday:         {Word(box.Service.Check([question], new Freshness(AsOf: box.Clock.Now.AddDays(-1))).Allowed[0])}   (for an investigation)");

        Heading("Somebody proposes: tutors should not need training to read safeguarding notes");
        var proposed = Schema.Compile(rules.Replace("(tutor & college->safeguarding_trained)", "tutor", StringComparison.Ordinal));
        var (impact, code, _) = box.Store.PreviewSchema(proposed);
        Console.WriteLine($"  {impact.Gained.Count:N0} gains, {impact.Lost.Count:N0} losses, {impact.Gained.Select(c => c.Subject).Distinct().Count():N0} people affected");
        foreach (var change in impact.Gained.Take(3))
        {
            Console.WriteLine($"  + {change}");
        }

        try
        {
            box.Store.PublishSchema(proposed, "admin", null);
        }
        catch (ConflictException error)
        {
            Console.WriteLine($"  publish without approval: refused. {error.Message}");
        }

        box.Store.PublishSchema(proposed, "admin", code);
        Console.WriteLine($"  publish with code {code}: done");
        return 0;
    }

    private static string Word(bool allowed) => allowed ? "ALLOWED" : "denied";

    private static void Heading(string text) => Console.WriteLine($"\n{text}");

    private static void Print(Reason reason, int depth = 1)
    {
        Console.WriteLine($"{new string(' ', depth * 2)}{(reason.Allowed ? "yes" : "no ")}  {reason.Text}");
        foreach (var inner in reason.Because)
        {
            Print(inner, depth + 1);
        }
    }
}
