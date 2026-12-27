using System.Diagnostics;
using Gatehouse.Core.Schemas;
using Gatehouse.Storage;

namespace Gatehouse.Cli;

internal static class Benchmark
{
    private const int Checks = 20_000;

    private static readonly string[] Permissions = ["view_profile", "view_attendance", "edit_marks", "view_safeguarding"];

    public static int Run(string rules, int students)
    {
        var watch = Stopwatch.StartNew();
        using var box = new Sandbox(rules, students);
        Console.WriteLine($"{box.College.Students.Count:N0} students, {box.Facts:N0} relationships, set up in {watch.Elapsed.TotalSeconds:N1} s\n");

        var random = new Random(1);
        var questions = Enumerable.Range(0, Checks).Select(_ => new Question(
            box.College.Teachers[random.Next(box.College.Teachers.Count)],
            Permissions[random.Next(Permissions.Length)],
            box.College.Students[random.Next(box.College.Students.Count)])).ToArray();

        Measure("check, first time", questions, q => box.Service.Check([q], Freshness.Any));
        Measure("check, repeated", questions, q => box.Service.Check([q], Freshness.Any));

        var cold = new PermissionService(box.Store, box.Clock, new PermissionOptions());
        watch.Restart();
        Parallel.ForEach(questions, new ParallelOptions { MaxDegreeOfParallelism = Environment.ProcessorCount }, q => cold.Check([q], Freshness.Any));
        Console.WriteLine($"{"check, first time, all cores",-34}{Checks / watch.Elapsed.TotalSeconds,10:N0} per second");

        var teacher = questions[0].Subject;
        Measure("which students may a teacher see", box.College.Teachers.Take(200), t => box.Service.WhatCan(t, "view_attendance", "student", Freshness.Now));
        watch.Restart();
        var byAsking = box.College.Students.Chunk(500).Sum(page =>
            cold.Check([.. page.Select(s => new Question(teacher, "view_attendance", s))], Freshness.Any).Allowed.Count(a => a));
        Console.WriteLine($"{"  the same by checking everybody",-34}{watch.Elapsed.TotalMicroseconds,10:N1} µs once, {byAsking} found");
        Measure("who may see a student", box.College.Students.Take(500), s => box.Service.WhoCan("view_safeguarding", s, Freshness.Now));

        var proposed = Schema.Compile(rules.Replace("(tutor & college->safeguarding_trained)", "tutor", StringComparison.Ordinal));
        watch.Restart();
        var (impact, _, _) = box.Store.PreviewSchema(proposed);
        Console.WriteLine($"{"preview of a rule change",-34}{watch.Elapsed.TotalSeconds,10:N2} s for {impact.Compared:N0} access lists, twice");
        return 0;
    }

    private static void Measure<T>(string name, IEnumerable<T> items, Action<T> work)
    {
        var times = new List<double>();
        foreach (var item in items)
        {
            var start = Stopwatch.GetTimestamp();
            work(item);
            times.Add(Stopwatch.GetElapsedTime(start).TotalMicroseconds);
        }

        times.Sort();
        Console.WriteLine($"{name,-34}{times[times.Count / 2],10:N1} µs median {times[(int)(times.Count * 0.99)],10:N1} µs 99th percentile");
    }
}
