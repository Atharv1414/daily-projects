using Kidney.Application;
using Kidney.Domain;
using Microsoft.Data.Sqlite;

namespace Kidney.Tests;

public sealed class SchemeTests : IDisposable
{
    private static readonly Actor National = new("national", null);
    private static readonly Actor Ashport = new("ashport", "Ashport");
    private static readonly Actor Carrow = new("carrow", "Carrow");

    private readonly string _path = Path.Combine(Path.GetTempPath(), $"scheme-{Guid.NewGuid():N}.db");
    private readonly Database _database;
    private readonly SchemeService _scheme;

    public SchemeTests()
    {
        _database = new Database($"Data Source={_path}");
        _database.Migrate();
        _scheme = new SchemeService(_database, TimeProvider.System);
    }

    public void Dispose()
    {
        SqliteConnection.ClearAllPools();
        foreach (var file in Directory.GetFiles(Path.GetTempPath(), Path.GetFileName(_path) + "*"))
        {
            File.Delete(file);
        }
    }

    private void Pair(string id, string centre, string donor, string patient) =>
        _scheme.Register(new NewParticipant(id, centre, donor, "A1 A2 B7 B8 DR1 DR4", 45, patient, "A1 A2 B7 B8 DR1 DR4", ""), National);

    /// <summary>A gives to B's patient and B to A's. C joins them as a ring of three: A to B, B to C, C to A.</summary>
    private ExchangeView RingWithBackup()
    {
        Pair("P1", "Ashport", "A", "B");
        Pair("P2", "Brackwell", "B", "A");
        Pair("P3", "Carrow", "B", "B");
        var run = _scheme.StartRun(National);
        return Assert.Single(run.Exchanges);
    }

    [Fact]
    public void A_ring_shrinks_to_the_swap_inside_it_when_somebody_drops_out()
    {
        var ring = RingWithBackup();
        Assert.Equal(3, ring.Transplants);

        var left = _scheme.ReportFailure(ring.Id, new FailureReport(Withdrawn: "P3"), ring.Version, Carrow);

        Assert.Equal(("reduced", 2), (left.State, left.Transplants));
        Assert.Equal("withdrawn", _scheme.Get("P3", National).Status);
        Assert.Equal("matched", _scheme.Get("P1", National).Status);
    }

    [Fact]
    public void A_ring_with_no_backup_left_sends_everyone_else_back_to_the_pool()
    {
        var ring = RingWithBackup();
        var gone = _scheme.ReportFailure(ring.Id, new FailureReport(Withdrawn: "P2"), ring.Version, National);
        Assert.Equal(("failed", 0), (gone.State, gone.Transplants));
        Assert.Equal("waiting", _scheme.Get("P1", National).Status);
        Assert.Equal("waiting", _scheme.Get("P3", National).Status);
    }

    [Fact]
    public void A_positive_test_is_remembered_in_the_next_run()
    {
        Pair("P1", "Ashport", "A", "B");
        Pair("P2", "Brackwell", "B", "A");
        var first = _scheme.StartRun(National);
        var swap = Assert.Single(first.Exchanges);
        _scheme.ReportFailure(swap.Id, new FailureReport(ReactionFrom: "P1", ReactionTo: "P2"), swap.Version, Ashport);
        _scheme.CloseRun(first.Id, National);

        Assert.Empty(_scheme.StartRun(National).Exchanges);
        Assert.Equal(1, _scheme.Get("P1", National).PreviousRuns);
    }

    [Fact]
    public void Two_centres_cannot_act_on_the_same_stale_news()
    {
        var ring = RingWithBackup();
        _scheme.ReportFailure(ring.Id, new FailureReport(Withdrawn: "P3"), ring.Version, Carrow);
        var error = Assert.Throws<KidneyException>(() => _scheme.Complete(ring.Id, ring.Version, National));
        Assert.Equal("stale", error.Code);
        Assert.Equal("done", _scheme.Complete(ring.Id, ring.Version + 1, National).State);
    }

    [Fact]
    public void A_centre_sees_its_own_entry_and_only_the_hospital_of_the_others()
    {
        var ring = RingWithBackup();
        var seen = Assert.Single(_scheme.GetRun(1, Ashport).Exchanges);
        Assert.Equal(ring.Id, seen.Id);
        string[] names = [.. seen.Gifts.SelectMany(g => new[] { g.FromEntry, g.ToEntry }).Distinct()];
        Assert.Equal(["P1", "another centre"], names.Order(StringComparer.Ordinal));
        Assert.Empty(_scheme.GetRun(1, new Actor("hexley", "Hexley")).Exchanges);
        Assert.Equal("not-found", Assert.Throws<KidneyException>(() => _scheme.Get("P2", Ashport)).Code);
    }

    [Fact]
    public void Only_one_run_can_be_open_and_it_closes_only_when_settled()
    {
        var ring = RingWithBackup();
        Assert.Equal("run-open", Assert.Throws<KidneyException>(() => _scheme.StartRun(National)).Code);
        Assert.Equal("unsettled", Assert.Throws<KidneyException>(() => _scheme.CloseRun(1, National)).Code);
        _scheme.Complete(ring.Id, ring.Version, National);
        Assert.Equal("closed", _scheme.CloseRun(1, National).State);
    }

    [Fact]
    public void A_paused_pair_is_left_out_of_the_run()
    {
        Pair("P1", "Ashport", "A", "B");
        Pair("P2", "Brackwell", "B", "A");
        _scheme.SetPaused("P2", true, National);
        Assert.Equal("wrong-state", Assert.Throws<KidneyException>(() => _scheme.SetPaused("P2", true, National)).Code);
        Assert.Empty(_scheme.StartRun(National).Exchanges);
    }

    [Fact]
    public void A_saved_run_can_be_proved_again_and_its_evidence_cannot_be_edited()
    {
        RingWithBackup();
        Assert.True(_scheme.Verify(1, National).Holds);
        var error = Assert.Throws<SqliteException>(() => _database.Write(db => db.Execute("UPDATE matching_run SET pool = '{}'")));
        Assert.Contains("evidence", error.Message, StringComparison.Ordinal);
        Assert.Throws<SqliteException>(() => _database.Write(db => db.Execute("DELETE FROM audit")));
    }

    [Fact]
    public void A_later_change_to_a_patient_does_not_disturb_an_old_proof()
    {
        var ring = RingWithBackup();
        _scheme.ReportFailure(ring.Id, new FailureReport(ReactionFrom: "P1", ReactionTo: "P2"), ring.Version, National);
        Assert.True(_scheme.Verify(1, National).Holds);
    }

    [Fact]
    public void An_altruist_still_helps_the_waiting_list_when_the_chain_fails()
    {
        _scheme.Register(new NewParticipant("A1", "Ashport", "O", "A1 A2 B7 B8 DR1 DR4", 50), Ashport);
        Pair("P1", "Brackwell", "A", "O");
        var chain = Assert.Single(_scheme.StartRun(National).Exchanges);
        Assert.Equal("waiting list", chain.Gifts[^1].ToEntry);
        var left = _scheme.ReportFailure(chain.Id, new FailureReport(Withdrawn: "P1"), chain.Version, National);
        Assert.Equal(("reduced", 1), (left.State, left.Transplants));
    }

    [Fact]
    public void Bad_registrations_change_nothing()
    {
        Pair("P1", "Ashport", "A", "B");
        Assert.Equal("duplicate-id", Assert.Throws<KidneyException>(() => Pair("P1", "Ashport", "A", "B")).Code);
        var self = new NewParticipant("P2", "Ashport", "A", "A1 B7 DR1", 45, "B", "A1 B7 DR1", "A1");
        Assert.Equal("bad-request", Assert.Throws<KidneyException>(() => _scheme.Register(self, National)).Code);
        Assert.Equal("not-found", Assert.Throws<KidneyException>(() => _scheme.Register(self with { Antibodies = "" }, Carrow)).Code);
        Assert.Equal("registered", Assert.Single(_scheme.Audit(National, 0, 50)).Action);
    }

    [Fact]
    public void A_half_exchange_held_in_place_by_an_earlier_goal_does_not_trap_the_search()
    {
        // The second run for this seed once split for ever: neither branch changed the relaxed answer.
        var run = new Simulator(1028, new SimulationSettings(Quarters: 2))
            .Run("most transplants", g => Optimiser.HierarchicalMatcher.Solve(g, Policy.MostTransplants, nodeLimit: 600).Exchanges);
        Assert.True(run.Completed > 0);
    }

    [Fact]
    public void A_simulation_repeats_exactly_and_adds_up()
    {
        var settings = new SimulationSettings(Quarters: 3, StartingPairs: 60, PairsPerQuarter: 15, AltruistsPerQuarter: 2);
        var first = new Simulator(8, settings).Run("uk", g => Optimiser.HierarchicalMatcher.Solve(g, Policy.Uk).Exchanges);
        var second = new Simulator(8, settings).Run("uk", g => Optimiser.HierarchicalMatcher.Solve(g, Policy.Uk).Exchanges);
        Assert.Equal(first, second);
        Assert.InRange(first.Completed, 1, first.Identified);
        Assert.InRange(first.Saved, 0, first.Completed);
    }
}
