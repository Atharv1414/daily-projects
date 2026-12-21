using System.Diagnostics;
using Microsoft.Extensions.Logging.Abstractions;
using Safeguarding.Application.Persistence;
using Safeguarding.Application.Services;
using Safeguarding.Domain;
using Safeguarding.Domain.Matching;

namespace Safeguarding.Cli.Simulation;

public sealed record RuleScore(MatchRule Rule, int Matches, int Wrong);

public sealed record RehearsalResult(
    IReadOnlyList<RunSummary> Runs,
    IReadOnlyList<RuleScore> Scores,
    int BankLines,
    int MatchedByHand,
    IReadOnlyDictionary<BreakKind, int> BreaksRaised,
    TimeSpan TimeInRuns);

/// <summary>
/// Plays a stretch of working days through the real services: files in, reconcile, fund the account next morning from
/// the result, and let two members of staff clear what the engine would not guess at. Then marks the engine's matches
/// against the answer key.
/// </summary>
public sealed class Rehearsal(string databasePath, MatchingOptions options, int seed, int scale = 1)
{
    /// <summary>The firm aims to hold this much more than it owes, to ride out receipts still in transit.</summary>
    public const long Headroom = 500_000;

    public UkCalendar Calendar { get; } = new();

    public ReconciliationService Reconciliation { get; private set; } = null!;

    public RehearsalResult Play(DateOnly start, int days)
    {
        var database = new Database(databasePath);
        database.Migrate();
        var imports = new ImportService(database, TimeProvider.System, NullLogger<ImportService>.Instance);
        var manual = new ManualMatchService(database, TimeProvider.System);
        Reconciliation = new ReconciliationService(
            database, Calendar, options, TimeProvider.System, NullLogger<ReconciliationService>.Instance);

        var firm = new SimulatedFirm(seed, Calendar, scale);
        var runs = new List<RunSummary>();
        var raised = new Dictionary<BreakKind, int>();
        var byHand = 0;
        long funding = 0;
        var timer = new Stopwatch();
        for (var (day, i) = (start, 0); i < days; day = Calendar.Next(day), i++)
        {
            var files = firm.Next(day, funding);
            imports.Cashbook(day, $"cashbook-{day:yyyyMMdd}.csv", files.Cashbook, "import-job");
            imports.Ledger(day, $"ledger-{day:yyyyMMdd}.csv", files.Ledger, "import-job");
            foreach (var statement in files.Statements)
            {
                imports.Statement(statement, "import-job");
            }

            timer.Start();
            var run = Reconciliation.Run(day, "scheduler");
            timer.Stop();
            runs.Add(run);
            foreach (var item in Reconciliation.Breaks(day, null, 0, 1, int.MaxValue).Items.Where(b => b.AgeDays == 0 || b.Kind == BreakKind.Overdue))
            {
                raised[item.Kind] = raised.GetValueOrDefault(item.Kind) + 1;
            }
            byHand += MatchByHand(day, firm, manual);
            funding = Headroom - run.Position.Surplus;
        }
        return new RehearsalResult(
            runs, Mark(firm), firm.Answers.Count, byHand, raised, timer.Elapsed);
    }

    /// <summary>Staff phone the bank or the acquirer, who tell them what a line is made of. That is the answer key.</summary>
    private int MatchByHand(DateOnly day, SimulatedFirm firm, ManualMatchService manual)
    {
        var open = Reconciliation.OpenItems(day);
        var cash = open.Where(o => o.Side == Side.Cashbook).ToDictionary(o => o.Name, o => o.Id);
        var count = 0;
        foreach (var line in open.Where(o => o.Side == Side.Bank))
        {
            var entries = firm.Answers[line.Name];
            if (entries.Count == 0 || !entries.All(cash.ContainsKey))
            {
                continue;
            }
            try
            {
                var match = manual.Propose([.. entries.Select(e => cash[e])], [line.Id], "Breakdown from the bank", "priya");
                manual.Decide(match.Id, approve: true, "marcus");
                count++;
            }
            catch (Application.SafeguardingException)
            {
                // The amounts do not agree yet: a correction is still to come.
            }
        }
        return count;
    }

    private List<RuleScore> Mark(SimulatedFirm firm) =>
        [.. Reconciliation.AutomaticMatches()
            .Where(m => m.BankRefs.Count > 0)
            .GroupBy(m => m.Rule)
            .OrderBy(g => g.Key)
            .Select(g => new RuleScore(
                g.Key,
                g.Count(),
                g.Count(m => !m.CashEntries.ToHashSet().SetEquals(m.BankRefs.SelectMany(b => firm.Answers[b])))))];
}
