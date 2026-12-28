using System.Collections.Concurrent;
using System.Diagnostics;
using Quayside.Raft;

namespace Quayside.Simulation;

public sealed record HuntResult(PlantedBug Bug, int Runs, RunResult? First, TimeSpan Elapsed);

public sealed record SurveyResult(int Runs, IReadOnlyList<RunResult> Failures, RunCounts Totals, long Operations, TimeSpan Elapsed);

/// <summary>Runs many seeds on all cores.</summary>
public static class Hunt
{
    /// <summary>Looks for the lowest seed that exposes a planted bug.</summary>
    public static HuntResult Find(PlantedBug bug, int maxRuns, int firstSeed = 1)
    {
        var clock = Stopwatch.StartNew();
        const int batch = 256;
        for (int start = 0; start < maxRuns; start += batch)
        {
            var found = new ConcurrentBag<RunResult>();
            Parallel.For(start, Math.Min(start + batch, maxRuns), i =>
            {
                RunResult run = World.Run(firstSeed + i, bug);
                if (run.Finding is not null)
                {
                    found.Add(run);
                }
            });
            if (found.MinBy(r => r.Seed) is { } first)
            {
                return new HuntResult(bug, first.Seed - firstSeed + 1, first, clock.Elapsed);
            }
        }

        return new HuntResult(bug, maxRuns, null, clock.Elapsed);
    }

    /// <summary>Runs the real code on many seeds and adds up what it went through.</summary>
    public static SurveyResult Survey(int runs, int firstSeed = 1)
    {
        var clock = Stopwatch.StartNew();
        var failures = new ConcurrentBag<RunResult>();
        var totals = new RunCounts();
        long operations = 0;
        Lock gate = new();
        Parallel.For(firstSeed, firstSeed + runs, seed =>
        {
            RunResult run = World.Run(seed);
            if (run.Finding is not null)
            {
                failures.Add(run);
            }

            lock (gate)
            {
                operations += run.History.Count;
                totals.Elections += run.Counts.Elections;
                totals.Crashes += run.Counts.Crashes;
                totals.NetworkSplits += run.Counts.NetworkSplits;
                totals.MessagesSent += run.Counts.MessagesSent;
                totals.MessagesLost += run.Counts.MessagesLost;
                totals.Snapshots += run.Counts.Snapshots;
                totals.Unanswered += run.Counts.Unanswered;
            }
        });
        return new SurveyResult(runs, [.. failures.OrderBy(f => f.Seed)], totals, operations, clock.Elapsed);
    }
}
