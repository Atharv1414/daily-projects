using System.Globalization;

namespace Gatehouse.Cli;

/// <summary>Invents a college group: staff, nested staff groups, courses, students and their guardians.</summary>
public sealed class CollegeGenerator(int students, int seed = 20261005)
{
    private const int StudentsPerCourse = 24;
    private const int CoursesPerStudent = 4;
    private const int TutorGroupSize = 22;

    public static readonly DateTimeOffset Now = new(2026, 10, 5, 9, 0, 0, TimeSpan.Zero);

    private static readonly string[] Colleges = ["northmoor", "wexcombe", "saltby"];

    private static readonly string[] Departments =
        ["maths", "science", "english", "computing", "construction", "health-care", "business", "art-design", "sport", "languages"];

    public IReadOnlyList<ObjectRef> Students { get; private set; } = [];

    public IReadOnlyList<ObjectRef> Teachers { get; private set; } = [];

    public IEnumerable<Relationship> Generate()
    {
        var random = new Random(seed);
        var facts = new List<Relationship>();
        var pupils = new List<ObjectRef>();
        var staff = new List<ObjectRef>();
        void Add(string fact, DateTimeOffset? until = null) => facts.Add(Relationship.Parse(fact, until));
        string Number(int n) => n.ToString("D5", CultureInfo.InvariantCulture);

        Add("trust:group#data_protection_officer@user:dpo");
        var perCollege = students / Colleges.Length;
        foreach (var college in Colleges)
        {
            Add($"college:{college}#trust@trust:group");
            Add($"college:{college}#principal@user:{college}-principal");
            Add($"college:{college}#staff@group:{college}-staff#member");
            Add($"college:{college}#safeguarding_lead@group:{college}-safeguarding#member");
            Add($"college:{college}#safeguarding_trained@group:{college}-trained#member");
            Add($"group:{college}-safeguarding#member@user:{college}-dsl");
            Add($"group:{college}-safeguarding#member@user:{college}-deputy-dsl");
            Add($"group:{college}-staff#member@group:{college}-safeguarding#member");

            var courseCount = perCollege * CoursesPerStudent / StudentsPerCourse;
            var teacherCount = Math.Max(Departments.Length, courseCount / 4);
            var collegeStaff = new List<string>();
            foreach (var department in Departments)
            {
                Add($"department:{college}-{department}#college@college:{college}");
                Add($"group:{college}-staff#member@group:{college}-{department}#member");
            }

            for (var t = 0; t < teacherCount; t++)
            {
                var name = $"{college}-t{Number(t)}";
                var department = Departments[t % Departments.Length];
                collegeStaff.Add(name);
                staff.Add(new ObjectRef("user", name));
                Add($"group:{college}-{department}#member@user:{name}");
                if (t < Departments.Length)
                {
                    Add($"department:{college}-{department}#head@user:{name}");
                }

                if (random.NextDouble() < 0.6)
                {
                    Add($"group:{college}-trained#member@user:{name}");
                }
            }

            for (var c = 0; c < courseCount; c++)
            {
                var course = $"course:{college}-c{Number(c)}";
                var d = c % Departments.Length;
                Add($"{course}#department@department:{college}-{Departments[d]}");
                Add($"{course}#teacher@user:{collegeStaff[(c / Departments.Length * Departments.Length + d) % teacherCount]}");
                if (random.NextDouble() < 0.08)
                {
                    Add($"{course}#teacher@user:{college}-cover{random.Next(20)}", Now.AddDays(random.Next(-20, 40)));
                }
            }

            for (var s = 0; s < perCollege; s++)
            {
                var id = $"{college}-s{Number(s)}";
                var student = $"student:{id}";
                pupils.Add(new ObjectRef("student", id));
                Add($"{student}#college@college:{college}");
                Add($"{student}#self@user:{id}");
                Add($"{student}#tutor@user:{collegeStaff[s / TutorGroupSize % teacherCount]}");
                foreach (var c in Enumerable.Range(0, CoursesPerStudent).Select(_ => random.Next(courseCount)).Distinct())
                {
                    Add($"{student}#course@course:{college}-c{Number(c)}");
                }

                // Aged 16 to 19: a guardian's access ends on the 18th birthday.
                var birthday18 = Now.AddDays(random.Next(-420, 730)).Date;
                for (var g = 0; g < (random.NextDouble() < 0.7 ? 2 : 1); g++)
                {
                    Add($"{student}#guardian@user:{id}-g{g}", new DateTimeOffset(birthday18, TimeSpan.Zero));
                }

                if (random.NextDouble() < 0.01)
                {
                    Add($"{student}#conflict@user:{collegeStaff[random.Next(teacherCount)]}");
                }
            }
        }

        // The safeguarding deputy at Northmoor has a child at the college.
        Add("student:northmoor-s00007#conflict@user:northmoor-deputy-dsl");
        Students = pupils;
        Teachers = staff;
        return facts;
    }
}
