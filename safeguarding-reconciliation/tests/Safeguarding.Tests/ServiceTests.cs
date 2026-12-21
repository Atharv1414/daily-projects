using System.Text;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging.Abstractions;
using Safeguarding.Application;
using Safeguarding.Application.Files;
using Safeguarding.Application.Persistence;
using Safeguarding.Application.Services;
using Safeguarding.Cli.Simulation;
using Safeguarding.Domain;
using Safeguarding.Domain.Matching;

namespace Safeguarding.Tests;

public sealed class ServiceTests : IDisposable
{
    private static readonly DateOnly Monday = new(2026, 9, 21);
    private static readonly DateOnly Tuesday = new(2026, 9, 22);
    private readonly DirectoryInfo _folder = Directory.CreateTempSubdirectory("safeguard-test");
    private readonly Database _database;
    private readonly ImportService _imports;
    private readonly ReconciliationService _service;
    private readonly ManualMatchService _manual;
    private long _closing;

    public ServiceTests()
    {
        _database = new Database(Path.Combine(_folder.FullName, "t.db"));
        _database.Migrate();
        _imports = new ImportService(_database, TimeProvider.System, NullLogger<ImportService>.Instance);
        _service = new ReconciliationService(
            _database, new UkCalendar(), MatchingOptions.Default, TimeProvider.System,
            NullLogger<ReconciliationService>.Instance);
        _manual = new ManualMatchService(_database, TimeProvider.System);
    }

    public void Dispose()
    {
        SqliteConnection.ClearAllPools();
        _folder.Delete(recursive: true);
    }

    private void Cashbook(DateOnly day, string name, params string[] lines) => _imports.Cashbook(
        day, name, Encoding.UTF8.GetBytes($"{CsvFiles.CashHeader}\n{string.Join('\n', lines)}"), "job");

    private void Ledger(DateOnly day, params string[] lines) => _imports.Ledger(
        day, $"ledger-{day}", Encoding.UTF8.GetBytes($"{CsvFiles.LedgerHeader}\n{string.Join('\n', lines)}"), "job");

    private void Bank(DateOnly day, params (string Id, long Pence, string Reference)[] lines)
    {
        var opening = _closing;
        _closing += lines.Sum(l => l.Pence);
        _imports.Statement(Camt053Writer.Write(new Statement(
            $"S-{day}", "SG", day, opening, _closing,
            [.. lines.Select(l => new StatementLine(l.Id, day, Scheme.FasterPayments, l.Pence, l.Reference, ""))])), "job");
    }

    /// <summary>£50 and two top-ups of £20 with blank bank references, so the £20s cannot be told apart.</summary>
    private void OpenMonday()
    {
        Cashbook(Monday, "cash-mon",
            "E1,SG,2026-09-21T09:00:00,FasterPayments,50.00,R1,", "E2,SG,2026-09-21T10:00:00,FasterPayments,20.00,R2,",
            "E3,SG,2026-09-21T11:00:00,FasterPayments,20.00,R3,");
        Ledger(Monday, "L1,ann,50.00", "L2,bo,20.00", "L3,cy,20.00");
        Bank(Monday, ("B1", 5000, "R1"), ("B2", 2000, ""), ("B3", 2000, ""));
    }

    private static void Refused(ErrorKind kind, string says, Action action)
    {
        var error = Assert.Throws<SafeguardingException>(action);
        Assert.Equal(kind, error.Kind);
        Assert.Contains(says, error.Message, StringComparison.OrdinalIgnoreCase);
    }

    [Fact]
    public void A_day_is_not_run_until_every_file_is_in()
    {
        Cashbook(Monday, "c", "E1,SG,2026-09-21T09:00:00,FasterPayments,50.00,R1,");
        Refused(ErrorKind.Conflict, "the ledger file, the bank statement for SG", () => _service.Run(Monday, "job"));
    }

    [Fact]
    public void Running_twice_gives_the_same_run_back()
    {
        OpenMonday();
        var first = _service.Run(Monday, "job");
        Assert.Equal(first, _service.Run(Monday, "someone else"));
        Assert.Single(_service.History(Monday));
        Assert.Equal(-4000, first.Position.Surplus); // the blank £20s are not counted until somebody explains them
    }

    [Fact]
    public void A_late_file_makes_a_new_version_and_keeps_the_old_one()
    {
        OpenMonday();
        var first = _service.Run(Monday, "job");
        Cashbook(Monday, "cash-mon-late", "E4,SG,2026-09-21T17:00:00,FasterPayments,5.00,R4,");
        var second = _service.Run(Monday, "job");
        Assert.Equal(2, second.Version);
        Assert.Equal(500, second.Position.CashbookBalance - first.Position.CashbookBalance);
        Assert.Equal(first, _service.Get(Monday, version: 1));
        Assert.Equal(1, _service.MatchesByRule(Monday)[MatchRule.Reference]);
    }

    [Fact]
    public void An_approved_manual_match_counts_the_money()
    {
        OpenMonday();
        _service.Run(Monday, "job");
        var open = _service.OpenItems(Monday).ToDictionary(o => o.Name, o => o.Id);
        var match = _manual.Propose([open["E2"], open["E3"]], [open["B2"], open["B3"]], "Bank confirmed by phone", "priya");
        Assert.Single(_service.History(Monday));
        Refused(ErrorKind.Conflict, "second person", () => _manual.Decide(match.Id, true, "priya"));
        Assert.Equal("Approved", _manual.Decide(match.Id, true, "marcus").Status);
        Assert.Equal(0, _service.Run(Monday, "job").Position.Surplus);
        Refused(ErrorKind.Conflict, "already been decided", () => _manual.Decide(match.Id, false, "marcus"));
        Refused(ErrorKind.Conflict, "already matched", () => _manual.Propose([open["E2"]], [open["B2"]], "again", "priya"));
    }

    [Fact]
    public void A_manual_match_cannot_sign_a_difference_away()
    {
        OpenMonday();
        _service.Run(Monday, "job");
        var open = _service.OpenItems(Monday).ToDictionary(o => o.Name, o => o.Id);
        Refused(ErrorKind.Invalid, "add up", () => _manual.Propose([open["E2"]], [open["B2"], open["B3"]], "close enough", "priya"));
        Refused(ErrorKind.Invalid, "each side", () => _manual.Propose([open["E2"]], [], "gone", "priya"));
        Refused(ErrorKind.NotFound, "no Bank item", () => _manual.Propose([open["E2"]], [999], "typo", "priya"));
    }

    [Fact]
    public void The_database_itself_refuses_self_approval_and_edits()
    {
        OpenMonday();
        _service.Run(Monday, "job");
        var open = _service.OpenItems(Monday).ToDictionary(o => o.Name, o => o.Id);
        var match = _manual.Propose([open["E2"]], [open["B2"]], "r", "priya");
        foreach (var sql in new[]
        {
            $"INSERT INTO manual_match_decisions VALUES ({match.Id}, 1, 'priya', 'now')",
            "UPDATE runs SET owed = 0", "DELETE FROM runs", "UPDATE bank_items SET pence = 1", "DELETE FROM files",
        })
        {
            using var connection = _database.Open();
            using var command = connection.CreateCommand();
            command.CommandText = sql;
            Assert.Throws<SqliteException>(() => command.ExecuteNonQuery());
        }
    }

    [Fact]
    public void Open_items_carry_over_and_close_the_next_day()
    {
        Cashbook(Monday, "c1", "E1,SG,2026-09-21T09:00:00,FasterPayments,50.00,R1,");
        Ledger(Monday, "L1,ann,50.00");
        Bank(Monday);
        Assert.Equal(5000, _service.Run(Monday, "job").Position.Shortfall);

        Cashbook(Tuesday, "c2");
        Ledger(Tuesday, "L2,ann,-1.00", "L3,bo,1.00");
        Bank(Tuesday, ("B1", 5000, "R1"));
        Assert.Equal(0, _service.Run(Tuesday, "job").Position.Shortfall);
        Assert.Equal(0, _service.Breaks(Tuesday, null, 0, 1, 50).Total);
        Assert.Equal(1, _service.Breaks(Monday, BreakKind.InTransit, 0, 1, 50).Total);
        Refused(ErrorKind.Conflict, "is closed", () => _service.Run(Monday, "job"));
        Refused(ErrorKind.Conflict, "is closed", () => Cashbook(Monday, "c1b", "E9,SG,2026-09-21T09:00:00,Card,1.00,,"));
    }

    [Fact]
    public void The_same_file_twice_is_harmless_but_a_changed_one_is_refused()
    {
        var content = Encoding.UTF8.GetBytes($"{CsvFiles.LedgerHeader}\nL1,ann,50.00");
        Assert.False(_imports.Ledger(Monday, "l", content, "job").AlreadyHeld);
        Assert.True(_imports.Ledger(Monday, "l", content, "job").AlreadyHeld);
        Refused(ErrorKind.Conflict, "reuses", () => _imports.Ledger(
            Monday, "l", Encoding.UTF8.GetBytes($"{CsvFiles.LedgerHeader}\nL2,ann,51.00"), "job"));
        Refused(ErrorKind.Conflict, "reuses", () => _imports.Ledger(
            Monday, "l2", Encoding.UTF8.GetBytes($"{CsvFiles.LedgerHeader}\nL9,ann,1.00\nL1,ann,51.00"), "job"));
        using var connection = _database.Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT count(*) FROM customer_entries";
        Assert.Equal(1L, command.ExecuteScalar());
    }

    [Fact]
    public void A_gap_between_statements_is_noticed()
    {
        Bank(Monday, ("B1", 5000, "R1"));
        _closing += 1;
        Refused(ErrorKind.Conflict, "statement is missing", () => Bank(Tuesday, ("B2", 100, "R2")));
    }

    [Theory]
    [InlineData(3)]
    [InlineData(4)]
    public void A_month_of_faults_is_matched_almost_without_error(int seed)
    {
        var result = new Rehearsal(Path.Combine(_folder.FullName, "month.db"), MatchingOptions.Default, seed).Play(Monday, 20);
        Assert.All(result.Runs, r => Assert.True(r.Position.Proves));
        Assert.True(result.Scores.Sum(s => s.Matches) > 4_000);
        Assert.InRange(result.Scores.Sum(s => s.Wrong), 0, 2);
        Assert.Equal(0, result.Scores.Where(s => s.Rule < MatchRule.CutOffWindow).Sum(s => s.Wrong));
        Assert.Contains(BreakKind.BankDuplicate, result.BreaksRaised.Keys);
    }
}
