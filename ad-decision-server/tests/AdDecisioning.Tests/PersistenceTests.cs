using AdDecisioning.Application.Persistence;
using AdDecisioning.Application.Services;
using AdDecisioning.Domain;
using Microsoft.Data.Sqlite;

namespace AdDecisioning.Tests;

public class PersistenceTests
{
    private static AdRequestDto Req(string id, string household = "hh-p") =>
        new(id, household, "London", Device.ConnectedTv, "drama-1", "drama", AgeRating.Fifteen, false, BreakPosition.MidRoll, 90, 5);

    [Fact]
    public async Task Restart_RebuildsDeliveredCountsAndHouseholdHistory()
    {
        var path = Path.Combine(Path.GetTempPath(), $"adserver-restart-{Guid.NewGuid():N}.db");
        try
        {
            Decision decision;
            await using (var db = await TestDb.CreateAsync(path))
            {
                decision = await db.Get<DecisionService>().DecideAsync(Req("restart-1"));
                db.Get<BeaconService>().Accept(decision.Ads.Select(a => (decision.DecisionId, a.Slot)).ToList());
                await db.DrainAsync();
            }

            await using var again = await TestDb.CreateAsync(path, seed: false);
            var state = again.Get<EngineState>();
            foreach (var ad in decision.Ads)
            {
                Assert.Equal(1, state.Ledger.Snapshot(ad.LineItemId).Delivered);
            }

            Assert.Equal(decision.PodSecondsFilled, state.Frequency.AdSecondsInLastHour("hh-p", again.Clock.Now.AddMinutes(1)));
        }
        finally
        {
            TestDb.Delete(path);
        }
    }

    [Fact]
    public async Task Impressions_AreAppendOnly()
    {
        await using var db = await TestDb.CreateAsync();
        var d = await db.Get<DecisionService>().DecideAsync(Req("ao-1"));
        db.Get<BeaconService>().Accept([(d.DecisionId, 1)]);
        await db.DrainAsync();

        await using var connection = await db.OpenAsync();
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "DELETE FROM impressions";
        var ex = await Assert.ThrowsAsync<SqliteException>(() => cmd.ExecuteNonQueryAsync());
        Assert.Contains("append-only", ex.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Schema_RejectsAPricedHouseLine()
    {
        await using var db = await TestDb.CreateAsync(seed: false);
        var house = Build.Line("house-x", Tier.House) with { CpmPence = 500 };
        await Assert.ThrowsAsync<SqliteException>(() => db.Get<AdStore>().UpsertLineItemAsync(house, null, db.Clock.Now));
    }

    [Fact]
    public async Task ExpiredReservation_IsReleasedBySweeper_AndALateBeaconIsFlagged()
    {
        await using var db = await TestDb.CreateAsync();
        var d = await db.Get<DecisionService>().DecideAsync(Req("late-1"));
        await db.DrainAsync();
        var state = db.Get<EngineState>();
        Assert.Equal(d.Ads.Count, state.Ledger.OpenReservations);

        db.Clock.Now = db.Clock.Now.AddMinutes(6);
        var (released, _, _) = db.Get<SweeperWorker>().Sweep();
        Assert.Equal(d.Ads.Count, released);

        db.Get<BeaconService>().Accept([(d.DecisionId, 1)]);
        await db.DrainAsync();
        var report = await db.Get<ReportService>().DeliveryAsync();
        Assert.Equal(1, report.Lines.Single(l => l.LineItemId == d.Ads[0].LineItemId).LateBeacons);
    }

    [Fact]
    public async Task ConcurrentRetriesOfOneRequest_ServeOneBreak()
    {
        await using var db = await TestDb.CreateAsync();
        var service = db.Get<DecisionService>();
        var results = await Task.WhenAll(Enumerable.Range(0, 20).Select(_ => Task.Run(() => service.DecideAsync(Req("dup-1")))));
        Assert.Single(results.Select(r => r.DecisionId).Distinct());
        await db.DrainAsync();
        await using var connection = await db.OpenAsync();
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "SELECT COUNT(*) FROM decisions WHERE request_id = 'dup-1'";
        Assert.Equal(1L, (long)(await cmd.ExecuteScalarAsync())!);
    }
}
