using System.Diagnostics;
using System.Globalization;
using Redline.Core.Crdt;

namespace Redline.Sim;

/// <summary>Times a long negotiation over a long contract, and compares it with the plain version.</summary>
public static class Benchmark
{
    public static void Run(TextWriter output, int edits)
    {
        ArgumentNullException.ThrowIfNull(output);
        var log = new List<Op>();
        var random = new Random(7);
        var draft = string.Concat(Enumerable.Range(1, 3_000).Select(i => $"{i}. The Supplier shall deliver the Goods within 30 days of the order date.\n"));
        Op start = new InsertOp(new OpId(0, 1), "draft", null, null, Side.Right, draft);
        log.Add(start);

        // Two editors in turn: bursts of single keystrokes in random places, then a deletion or a decision.
        DraftSession[] sides = [new(1, "buyer", [start]), new(2, "seller", [start])];
        var latencies = new List<double>(edits);
        while (log.Count <= edits)
        {
            var me = sides[log.Count % 2];
            var before = me.Outbox.Count;
            var at = random.Next(me.Document.Length - 50);
            for (var i = 0; i < 12; i++)
            {
                Time(() => me.Insert(at + i, "x"));
            }

            at = random.Next(me.Document.Length - 50);
            Time(() => me.Delete(at, 20));
            if (me.Outbox.Count > 40 && me.Document.FindChange(new OpId(3 - me.Replica, 1)) is not null && random.Next(2) == 0)
            {
                var theirs = sides[2 - me.Replica].Outbox.OfType<InsertOp>().ToList();
                var pick = theirs[random.Next(theirs.Count)].ChangeId!.Value;
                if (me.Document.DecisionsOn(pick).Count == 0)
                {
                    Time(() => me.Accept(pick));
                }
            }

            var made = me.Outbox.Skip(before).ToList();
            sides[2 - me.Replica].Receive(made);
            log.AddRange(made);
        }

        latencies.Sort();
        Print($"contract length on screen      {sides[0].Document.Length:N0} characters");
        Print($"operations                     {log.Count:N0}, held as {sides[0].Document.RunCount:N0} runs");
        Print($"local edit, median / 99th      {latencies[latencies.Count / 2]:F1} / {latencies[(int)(latencies.Count * 0.99)]:F1} µs");

        var fast = Load(log, out var document);
        Print($"reload from the whole log      {fast:F0} ms ({log.Count / fast:N0} operations per ms)");
        var clock = Stopwatch.StartNew();
        _ = document.Segments();
        Print($"render the redline             {clock.Elapsed.TotalMilliseconds:F1} ms");

        var reference = new ReferenceDocument();
        clock.Restart();
        log.ForEach(reference.Apply);
        Print($"reload, one node per character {clock.Elapsed.TotalMilliseconds:F0} ms");
        clock.Restart();
        var length = reference.ScreenText().Length;
        Print($"  and to find one position     {clock.Elapsed.TotalMilliseconds:F0} ms (walks the whole text)");
        Print($"same result                    {length == document.Length && reference.Fingerprint() == document.Fingerprint()}");

        void Time(Action edit)
        {
            var started = Stopwatch.GetTimestamp();
            edit();
            latencies.Add(Stopwatch.GetElapsedTime(started).TotalMicroseconds);
        }

        void Print(FormattableString line) => output.WriteLine(line.ToString(CultureInfo.InvariantCulture));
    }

    private static double Load(List<Op> log, out ContractDocument document)
    {
        // Best of three, so the first run pays for JIT compilation.
        var best = double.MaxValue;
        document = new ContractDocument();
        for (var run = 0; run < 3; run++)
        {
            document = new ContractDocument();
            var clock = Stopwatch.StartNew();
            foreach (var op in log)
            {
                document.Apply(op);
            }

            best = Math.Min(best, clock.Elapsed.TotalMilliseconds);
        }

        return best;
    }
}
