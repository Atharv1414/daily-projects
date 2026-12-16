using System.Diagnostics;
using System.Globalization;
using Redline.Sim;

CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
switch (args.FirstOrDefault())
{
    case "demo":
        Demo.Run(Console.Out);
        return 0;
    case "bench":
        Benchmark.Run(Console.Out, Number("--edits", 100_000));
        return 0;
    case "converge":
        return Converge(Number("--runs", 200), Number("--people", 5), Number("--rounds", 150), Number("--seed", 1));
    default:
        Console.Error.WriteLine("usage: redline-sim demo | bench [--edits N] | converge [--runs N] [--people N] [--rounds N] [--seed N]");
        return 2;
}

int Number(string name, int fallback)
{
    var at = Array.IndexOf(args, name);
    return at < 0 ? fallback
        : at + 1 < args.Length && int.TryParse(args[at + 1], NumberStyles.None, CultureInfo.InvariantCulture, out var value) && value > 0 ? value
        : throw new ArgumentException($"{name} needs a positive whole number.");
}

static int Converge(int runs, int people, int rounds, int seed)
{
    var clock = Stopwatch.StartNew();
    var (failed, operations, delivered, duplicates, buffered) = (0, 0L, 0L, 0L, 0);
    for (var i = 0; i < runs; i++)
    {
        var result = Negotiation.Run(people, rounds, seed + i);
        var reference = new ReferenceDocument();
        foreach (var op in result.Log)
        {
            reference.Apply(op);
        }

        if (!result.Converged || reference.Fingerprint() != result.Fingerprint)
        {
            failed++;
            Console.WriteLine($"seed {seed + i}: copies differ");
        }

        operations += result.Operations;
        delivered += result.Delivered;
        duplicates += result.Duplicates;
        buffered = Math.Max(buffered, result.MostBuffered);
    }

    Console.WriteLine($"{runs} negotiations, {people} people each, {operations:N0} operations, {delivered:N0} deliveries");
    Console.WriteLine($"{duplicates:N0} duplicates ignored, up to {buffered} operations held back waiting for an earlier one");
    Console.WriteLine($"{runs - failed} of {runs} ended with identical copies that also match the reference ({clock.Elapsed.TotalSeconds:F1} s)");
    return failed == 0 ? 0 : 1;
}
