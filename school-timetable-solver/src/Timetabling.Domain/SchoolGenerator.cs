namespace Timetabling.Domain;

/// <summary>
/// Builds a realistic, seeded 11-16 secondary school: Years 7-11, <c>forms</c> tutor groups per year, a full
/// 30-period week for every group (UK schools timetable every period), Key Stage 4 option blocks that release a
/// whole year group at once, departments staffed to about 80% contact time, part-time staff, specialist rooms.
/// </summary>
public static class SchoolGenerator
{
    private sealed record Course(string Subject, int Periods, int Doubles, RoomKind Kind, bool Morning = false);

    private static readonly Course[] KeyStage3 =
    [
        new("English", 4, 0, RoomKind.General, true),
        new("Maths", 4, 0, RoomKind.General, true),
        new("Science", 4, 1, RoomKind.Science),
        new("History", 2, 0, RoomKind.General),
        new("Geography", 2, 0, RoomKind.General),
        new("MFL", 3, 0, RoomKind.General),
        new("Computing", 1, 0, RoomKind.Computing),
        new("Art", 2, 1, RoomKind.Art),
        new("Music", 1, 0, RoomKind.Music),
        new("Drama", 1, 0, RoomKind.Drama),
        new("PE", 2, 1, RoomKind.Sports),
        new("RE", 1, 0, RoomKind.General),
        new("PSHE", 1, 0, RoomKind.General),
        new("DT", 2, 1, RoomKind.Technology),
    ];

    private static readonly Course[] KeyStage4Core =
    [
        new("English", 5, 0, RoomKind.General, true),
        new("Maths", 4, 0, RoomKind.General, true),
        new("Science", 5, 1, RoomKind.Science),
        new("PE", 2, 1, RoomKind.Sports),
        new("RE", 1, 0, RoomKind.General),
        new("PSHE", 1, 0, RoomKind.General),
    ];

    /// <summary>Four option blocks of three periods each; every block runs six classes side by side.</summary>
    private static readonly (string Subject, RoomKind Kind)[][] OptionBlocks =
    [
        [("History", RoomKind.General), ("Geography", RoomKind.General), ("MFL", RoomKind.General), ("Computing", RoomKind.Computing), ("Art", RoomKind.Art), ("Business", RoomKind.General)],
        [("History", RoomKind.General), ("Geography", RoomKind.General), ("MFL", RoomKind.General), ("Music", RoomKind.Music), ("DT", RoomKind.Technology), ("Sport Studies", RoomKind.Sports)],
        [("Geography", RoomKind.General), ("History", RoomKind.General), ("Drama", RoomKind.Drama), ("Art", RoomKind.Art), ("Computing", RoomKind.Computing), ("Triple Science", RoomKind.Science)],
        [("History", RoomKind.General), ("Geography", RoomKind.General), ("MFL", RoomKind.General), ("Business", RoomKind.General), ("Food", RoomKind.Technology), ("RE", RoomKind.General)],
    ];

    private static readonly Dictionary<string, string> Department = new(StringComparer.Ordinal)
    {
        ["English"] = "ENG",
        ["Maths"] = "MAT",
        ["Science"] = "SCI",
        ["Triple Science"] = "SCI",
        ["History"] = "HUM",
        ["Geography"] = "HUM",
        ["RE"] = "HUM",
        ["PSHE"] = "HUM",
        ["Business"] = "HUM",
        ["MFL"] = "MFL",
        ["Computing"] = "CMP",
        ["Art"] = "ART",
        ["Music"] = "MUS",
        ["Drama"] = "DRA",
        ["DT"] = "DTE",
        ["Food"] = "DTE",
        ["PE"] = "PEd",
        ["Sport Studies"] = "PEd",
    };

    private static readonly string[] FirstInitials = ["A", "B", "C", "D", "E", "F", "G", "H", "J", "K", "L", "M", "N", "P", "R", "S", "T", "Y", "Z"];

    private static readonly string[] Surnames =
    [
        "Okafor", "Patel", "Hughes", "Kowalski", "Begum", "Murray", "Adeyemi", "Lloyd", "Chen", "Davies", "Nowak", "Hussain", "Walsh",
        "Evans", "Mensah", "Fraser", "Ahmed", "Price", "Singh", "Brennan", "Clarke", "Osei", "Rees", "Kaur", "Doyle", "Iqbal", "Morgan",
        "Fletcher", "Nkemelu", "Sharma", "Barker", "Quinn", "Thomas", "Akhtar", "Bell", "Jenkins", "Lewis", "Gill", "Harding", "Owusu",
    ];

    public static Problem Generate(int seed = 42, int forms = 6)
    {
        if (forms is < 1 or > 12)
        {
            throw new ArgumentOutOfRangeException(nameof(forms), "1-12 forms per year");
        }

        var rng = new Random(seed);
        var week = Week.SixPeriodDay;
        var letters = "ABCDEFGHJKLM";
        var groups = new List<Group>();
        for (var year = 7; year <= 11; year++)
        {
            for (var f = 0; f < forms; f++)
            {
                groups.Add(new Group($"{year}{letters[f]}", year, rng.Next(24, 31)));
            }
        }

        // Lessons to staff: (activity id, subject, groups, length, kind, size, morning) — one session each, except options.
        var demand = new List<(string Id, string Subject, string[] Groups, int Length, (string Subject, RoomKind Kind, int Size)[] Sessions, bool Morning)>();
        foreach (var group in groups)
        {
            var courses = group.Year <= 9 ? KeyStage3 : KeyStage4Core;
            foreach (var course in courses)
            {
                var n = 0;
                for (var d = 0; d < course.Doubles; d++)
                {
                    demand.Add(($"{group.Id}-{Code(course.Subject)}-{++n}", course.Subject, [group.Id], 2, [(course.Subject, course.Kind, group.Size)], false));
                }

                for (var s = 0; s < course.Periods - (2 * course.Doubles); s++)
                {
                    demand.Add(($"{group.Id}-{Code(course.Subject)}-{++n}", course.Subject, [group.Id], 1, [(course.Subject, course.Kind, group.Size)], course.Morning));
                }
            }
        }

        for (var year = 10; year <= 11; year++)
        {
            var yearGroups = groups.Where(g => g.Year == year).Select(g => g.Id).ToArray();
            var students = groups.Where(g => g.Year == year).Sum(g => g.Size);
            for (var b = 0; b < OptionBlocks.Length; b++)
            {
                var block = OptionBlocks[b];
                // About 27 students per option class: six classes for a six-form year, two for a two-form year.
                var classes = Math.Max(2, (int)Math.Round(students / 27.0));
                var sessions = Enumerable.Range(0, classes)
                    .Select(k => (block[k % block.Length].Subject, block[k % block.Length].Kind, Math.Min(30, (students / classes) + rng.Next(-3, 3))))
                    .ToArray();
                for (var lesson = 1; lesson <= 3; lesson++)
                {
                    demand.Add(($"Y{year}-OPT{(char)('A' + b)}-{lesson}", $"Option block {(char)('A' + b)}", yearGroups, 1, sessions, false));
                }
            }
        }

        // Staffing: enough teachers per department for ~80% contact time, a few part-time.
        var load = new Dictionary<string, int>(StringComparer.Ordinal);
        foreach (var lesson in demand)
        {
            foreach (var session in lesson.Sessions)
            {
                var dept = Department[session.Subject];
                load[dept] = load.GetValueOrDefault(dept) + lesson.Length;
            }
        }

        var teachers = new List<Teacher>();
        var capacity = new Dictionary<string, int>(StringComparer.Ordinal);
        var usedNames = new HashSet<string>(StringComparer.Ordinal);
        foreach (var (dept, periods) in load.OrderBy(kv => kv.Key, StringComparer.Ordinal))
        {
            var subjects = Department.Where(kv => kv.Value == dept).Select(kv => kv.Key).ToArray();
            var remaining = periods;
            var n = 0;
            while (remaining > 0)
            {
                n++;
                var partTime = n > 1 && rng.NextDouble() < 0.18;
                var unavailable = new List<int>();
                if (partTime)
                {
                    var dayOff = rng.Next(week.Days);
                    unavailable.AddRange(Enumerable.Range(dayOff * week.PeriodsPerDay, week.PeriodsPerDay));
                }

                var id = $"{dept.ToUpperInvariant()}{n}";
                var cap = Math.Min(remaining, partTime ? 16 : 22);
                capacity[id] = cap;
                remaining -= cap;
                teachers.Add(new Teacher(id, Name(rng, usedNames), subjects, 5, unavailable));
            }
        }

        // Assign each lesson to a teacher, keeping one teacher per group per subject where possible.
        var assigned = new Dictionary<string, int>(StringComparer.Ordinal);
        var owner = new Dictionary<(string Group, string Subject), string>();
        var activities = new List<Activity>();
        foreach (var lesson in demand.OrderByDescending(l => l.Sessions.Length))
        {
            var sessionList = new List<Session>();
            foreach (var session in lesson.Sessions)
            {
                var dept = Department[session.Subject];
                var key = (lesson.Groups.Length == 1 ? lesson.Groups[0] : lesson.Id[..^2] + session.Subject + sessionList.Count, session.Subject);
                if (!owner.TryGetValue(key, out var teacher) || sessionList.Any(s => s.TeacherId == teacher))
                {
                    teacher = teachers
                        .Where(t => t.Id.StartsWith(dept.ToUpperInvariant(), StringComparison.Ordinal) && sessionList.All(s => s.TeacherId != t.Id))
                        .OrderBy(t => (double)assigned.GetValueOrDefault(t.Id) / capacity[t.Id])
                        .ThenBy(t => t.Id, StringComparer.Ordinal)
                        .First().Id;
                    owner[key] = teacher;
                }

                assigned[teacher] = assigned.GetValueOrDefault(teacher) + lesson.Length;
                sessionList.Add(new Session(teacher, session.Kind, session.Size, lesson.Sessions.Length > 1 ? session.Subject : null));
            }

            activities.Add(new Activity(lesson.Id, lesson.Subject, lesson.Groups, sessionList, lesson.Length, lesson.Morning));
        }

        // Rooms: enough of each kind for the peak plus slack; general rooms get teacher home rooms.
        var rooms = new List<Room>();
        foreach (var kind in Enum.GetValues<RoomKind>())
        {
            var periods = activities.Sum(a => a.Sessions.Count(s => s.RoomKind == kind) * a.Length);
            var peak = activities.Max(a => a.Sessions.Count(s => s.RoomKind == kind));
            var count = Math.Max(peak, (int)Math.Ceiling(periods / (week.Count * 0.82)));
            if (periods == 0)
            {
                continue;
            }

            for (var k = 1; k <= count; k++)
            {
                var capacityOfRoom = kind == RoomKind.Sports ? 60 : 30 + (k % 3);
                rooms.Add(new Room($"{RoomCode(kind)}{k:00}", kind, capacityOfRoom));
            }
        }

        var general = rooms.Where(r => r.Kind == RoomKind.General).ToList();
        var homeDepts = new HashSet<string>(["ENG", "MAT", "HUM", "MFL"], StringComparer.Ordinal);
        var nextRoom = 0;
        for (var t = 0; t < teachers.Count; t++)
        {
            var dept = teachers[t].Id[..3];
            if (homeDepts.Contains(dept) && nextRoom < general.Count)
            {
                teachers[t] = teachers[t] with { HomeRoom = general[nextRoom++].Id };
            }
        }

        for (var k = 1; k <= 3; k++)
        {
            teachers.Add(new Teacher($"CS{k}", Name(rng, usedNames) + " (cover supervisor)", [], 6, [], null, CoverSupervisor: true));
        }

        return new Problem($"Hollinsford Academy ({forms}-form entry)", week, teachers, rooms, groups, activities, new SoftWeights());
    }

    private static string Name(Random rng, HashSet<string> used)
    {
        while (true)
        {
            var name = $"{(rng.Next(2) == 0 ? "Ms" : "Mr")} {FirstInitials[rng.Next(FirstInitials.Length)]}. {Surnames[rng.Next(Surnames.Length)]}";
            if (used.Add(name))
            {
                return name;
            }
        }
    }

    private static string Code(string subject) => subject switch
    {
        "PE" => "PE",
        "RE" => "RE",
        "DT" => "DT",
        "MFL" => "MFL",
        "PSHE" => "PSHE",
        _ => subject[..3].ToUpperInvariant(),
    };

    private static string RoomCode(RoomKind kind) => kind switch
    {
        RoomKind.General => "G",
        RoomKind.Science => "LAB",
        RoomKind.Computing => "ICT",
        RoomKind.Art => "ART",
        RoomKind.Music => "MUS",
        RoomKind.Drama => "DRA",
        RoomKind.Technology => "TEC",
        RoomKind.Sports => "SPT",
        _ => "R",
    };
}
