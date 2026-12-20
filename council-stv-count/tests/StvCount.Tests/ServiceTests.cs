using System.Collections.Immutable;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.Logging.Abstractions;
using StvCount.Application;
using StvCount.Application.Persistence;
using StvCount.Domain;

namespace StvCount.Tests;

/// <summary>The services on a real SQLite file, one per test.</summary>
public sealed class ServiceTests : IDisposable
{
    private const string Officer = "Returning officer";

    private readonly string _path = Path.Combine(Path.GetTempPath(), $"stv-test-{Guid.NewGuid():N}.db");
    private readonly Database _database;
    private readonly ContestService _contests;
    private readonly BatchIntake _intake;
    private readonly Adjudication _adjudication;
    private readonly Counting _counting;
    private readonly AuditLog _audit;

    public ServiceTests()
    {
        _database = new(_path);
        _database.Migrate();
        _contests = new(_database, TimeProvider.System);
        _intake = new(_database, TimeProvider.System);
        _adjudication = new(_database, TimeProvider.System);
        _counting = new(_database, TimeProvider.System, NullLogger<Counting>.Instance);
        _audit = new(_database);
    }

    public void Dispose()
    {
        using (var connection = new SqliteConnection($"Data Source={_path}"))
        {
            SqliteConnection.ClearPool(connection);
        }

        foreach (var file in new[] { _path, _path + "-wal", _path + "-shm" })
        {
            File.Delete(file);
        }
    }

    private long Contest(int papers, int seats = 2) => _contests.Create(Officer, new(
        "Testshire", "Pier", seats, papers, [.. "ABCD".Select((c, i) => new Candidate(i, c.ToString(), "Independent"))])).Id;

    private static ImmutableArray<string> Marks(string ranking) =>
        [.. "ABCD".Select(c => ranking.IndexOf(c, StringComparison.Ordinal) is var at and >= 0 ? $"{at + 1}" : string.Empty)];

    private static ScannedBatch Batch(int number, params string[] rankings) => new(
        number, rankings.Length, [.. rankings.Select((r, i) => new ScannedPaper($"{number}-{i:000}", Marks(r)))]);

    private static CountingException Refused(ErrorKind kind, Action action)
    {
        var refusal = Assert.Throws<CountingException>(action);
        Assert.Equal(kind, refusal.Kind);
        return refusal;
    }

    private long ReadyContest(params string[] rankings)
    {
        var id = Contest(rankings.Length);
        _intake.Receive("Scanner", id, Batch(1, rankings));
        return id;
    }

    [Fact]
    public void Migrate_CanRunAgain()
    {
        _database.Migrate();
        Assert.True(Contest(1) > 0);
    }

    [Fact]
    public void ABatchWhoseCountDiffersFromItsHeader_IsRefusedWhole()
    {
        var id = Contest(5);
        Refused(ErrorKind.Invalid, () => _intake.Receive("Scanner", id, Batch(1, "A", "B") with { DeclaredPapers = 3 }));
        Assert.Equal(0, _contests.GetProgress(id).Received);
    }

    [Fact]
    public void SendingTheSameBatchTwice_CountsItOnce()
    {
        var id = Contest(5);
        Assert.False(_intake.Receive("Scanner", id, Batch(1, "A", "B")).AlreadyReceived);
        Assert.True(_intake.Receive("Scanner", id, Batch(1, "A", "B")).AlreadyReceived);
        Assert.Equal(2, _contests.GetProgress(id).Received);
        Refused(ErrorKind.Conflict, () => _intake.Receive("Scanner", id, Batch(1, "A", "C")));
    }

    [Fact]
    public void APaperAlreadyInAnotherBatch_IsNamedAndNothingIsStored()
    {
        var id = Contest(9);
        _intake.Receive("Scanner", id, Batch(1, "A", "B"));
        var mixed = new ScannedBatch(2, 2, [new("2-000", Marks("A")), new("1-001", Marks("B"))]);

        Assert.Contains("1-001", Refused(ErrorKind.Conflict, () => _intake.Receive("Scanner", id, mixed)).Message, StringComparison.Ordinal);
        Assert.Equal(2, _contests.GetProgress(id).Received);
    }

    [Fact]
    public void MorePapersThanWereVerified_AreRefused()
    {
        var id = Contest(2);
        Refused(ErrorKind.Conflict, () => _intake.Receive("Scanner", id, Batch(1, "A", "B", "C")));
    }

    [Fact]
    public async Task TheSameBatchFromManyScannersAtOnce_IsStoredOnce()
    {
        var id = Contest(50);
        var batch = Batch(1, "AB", "B", "CD");
        var receipts = await Task.WhenAll(Enumerable.Range(0, 12).Select(_ => Task.Run(() => _intake.Receive("Scanner", id, batch))));

        Assert.Single(receipts, r => !r.AlreadyReceived);
        Assert.Equal(3, _contests.GetProgress(id).Received);
    }

    [Fact]
    public void TwoAdjudicatorsWhoAgree_SettleAPaper()
    {
        var id = Contest(1);
        _intake.Receive("Scanner", id, new(1, 1, [new("X1", ["X", "", "", ""])]));
        var asFirstForA = new Ruling([0], null);

        Assert.Equal(RulingOutcome.AwaitingSecondOpinion, _adjudication.Rule("Morag", false, id, "X1", asFirstForA));
        Assert.Empty(_adjudication.Queue(id, "Morag", false, 10));
        Refused(ErrorKind.Conflict, () => _adjudication.Rule("Morag", false, id, "X1", asFirstForA));
        Assert.Equal(RulingOutcome.Settled, _adjudication.Rule("Callum", false, id, "X1", asFirstForA));
        Assert.Equal(1, _contests.GetProgress(id).Valid);
    }

    [Fact]
    public void AdjudicatorsWhoDisagree_SendThePaperToTheReturningOfficer()
    {
        var id = Contest(1);
        _intake.Receive("Scanner", id, new(1, 1, [new("X1", ["X", "", "", ""])]));
        var reject = new Ruling(null, RejectionGround.UnmarkedOrUncertain);

        Refused(ErrorKind.Conflict, () => _adjudication.Rule(Officer, true, id, "X1", reject));
        _adjudication.Rule("Morag", false, id, "X1", new([0], null));
        Assert.Equal(RulingOutcome.Escalated, _adjudication.Rule("Callum", false, id, "X1", reject));
        Refused(ErrorKind.Conflict, () => _adjudication.Rule("Isla", false, id, "X1", reject));
        Assert.Equal(RulingOutcome.Settled, _adjudication.Rule(Officer, true, id, "X1", reject));
        Assert.Equal(1, _contests.GetProgress(id).Rejected);
    }

    [Fact]
    public void ARulingMustBeEitherPreferencesOrAGround()
    {
        var id = Contest(1);
        Refused(ErrorKind.Invalid, () => _adjudication.Rule("Morag", false, id, "X1", new(null, null)));
        Refused(ErrorKind.Invalid, () => _adjudication.Rule("Morag", false, id, "X1", new([0, 0], null)));
    }

    [Fact]
    public void CountingWaitsForEveryPaperAndEveryDecision()
    {
        var id = Contest(3);
        _intake.Receive("Scanner", id, Batch(1, "A", "B"));
        Refused(ErrorKind.Conflict, () => _counting.Count(Officer, id));
        _intake.Receive("Scanner", id, new(2, 1, [new("X1", ["", "", "", ""])]));
        Assert.Contains("doubtful", Refused(ErrorKind.Conflict, () => _counting.Count(Officer, id)).Message, StringComparison.Ordinal);
    }

    [Fact]
    public void ALot_IsRecordedReplayedOnRecountAndAudited()
    {
        var id = ReadyContest("A", "A", "A", "A", "A", "BA", "BA", "CA", "CA", "D", "D", "D", "D");
        var stopped = _counting.Count(Officer, id);
        Papers.Same([1, 2], stopped.Record.Pending!.Tied);
        Refused(ErrorKind.Conflict, () => _counting.Declare(Officer, id));
        Refused(ErrorKind.Invalid, () => _counting.RecordLot(Officer, id, 3));

        var resumed = _counting.RecordLot(Officer, id, 2);
        Assert.Equal(2, resumed.Record.Stages[1].Subject);
        Refused(ErrorKind.Conflict, () => _counting.RecordLot(Officer, id, 1));

        var recount = _counting.Count(Officer, id);
        Papers.Same(resumed.Record.Elected, recount.Record.Elected);
        Assert.Equal(3, recount.RunNumber);
        Assert.Contains(_audit.Entries(id), e => e.Action == "lot.drawn");
    }

    [Fact]
    public void ADeclaration_IsFinalAndPublishesPapersAnyoneCanCount()
    {
        var id = ReadyContest("AB", "AB", "AB", "AC", "B", "C", "C", "D");
        Refused(ErrorKind.NotFound, () => _counting.Result(id));
        Refused(ErrorKind.Conflict, () => _counting.Declare(Officer, id));
        _counting.Count(Officer, id);
        var declared = _counting.Declare(Officer, id);

        Refused(ErrorKind.Conflict, () => _counting.Declare(Officer, id));
        Refused(ErrorKind.Conflict, () => _counting.Count(Officer, id));
        var published = BltFile.Read(_counting.PublishedPapers(id));
        Assert.Equal(declared.Run.Fingerprint, published.Profile.Fingerprint());
        Papers.Same(declared.Run.Record.Elected, StatutoryCounter.Count(published.Profile, published.Seats).Elected);
    }

    [Fact]
    public void TheDatabaseItself_RefusesChangesAfterTheDeclaration()
    {
        var id = ReadyContest("AB", "AB", "AB", "AC", "B", "C", "C", "D");
        _counting.Count(Officer, id);
        _counting.Declare(Officer, id);

        Assert.Throws<SqliteException>(() => Sql("UPDATE paper SET ranking = '3' WHERE paper_no = '1-000'"));
        Assert.Throws<SqliteException>(() => Sql("UPDATE count_run SET record = '{}'"));
        Assert.Throws<SqliteException>(() => Sql("DELETE FROM audit"));
    }

    [Fact]
    public void AnEditMadeBehindTheTriggers_BreaksTheAuditChainAtThatEntry()
    {
        var id = ReadyContest("AB", "AB", "AB", "AC", "B", "C", "C", "D");
        _counting.Count(Officer, id);
        Assert.Null(_audit.FirstBrokenEntry(id));

        Sql("DROP TRIGGER audit_no_update");
        Sql("UPDATE audit SET actor = 'Nobody' WHERE seq = 2");
        Assert.Equal(2, _audit.FirstBrokenEntry(id));
    }

    [Fact]
    public void ARecordDoctoredInTheDatabase_CannotBeDeclared()
    {
        var id = ReadyContest("AB", "AB", "AB", "AC", "B", "C", "C", "D");
        var run = _counting.Count(Officer, id);
        Sql("DROP TRIGGER count_run_no_update");
        var honest = string.Join(',', run.Record.Elected);
        Sql($"UPDATE count_run SET record = replace(record, '\"Elected\":[{honest}],\"Pending\"', '\"Elected\":[0,3],\"Pending\"')");

        Assert.Contains("independent check", Refused(ErrorKind.Conflict, () => _counting.Declare(Officer, id)).Message, StringComparison.Ordinal);
    }

    private void Sql(string sql)
    {
        using var connection = new SqliteConnection($"Data Source={_path};Pooling=False");
        connection.Open();
        using var command = connection.CreateCommand();
#pragma warning disable CA2100 // Test-only statements written in this file.
        command.CommandText = sql;
#pragma warning restore CA2100
        command.ExecuteNonQuery();
    }
}
