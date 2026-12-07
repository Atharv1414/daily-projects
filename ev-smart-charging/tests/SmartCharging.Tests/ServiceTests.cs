using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using SmartCharging.Application;
using SmartCharging.Application.Persistence;
using SmartCharging.Application.Services;
using SmartCharging.Domain;

namespace SmartCharging.Tests;

public class ServiceTests
{
    [Fact]
    public async Task Migrate_SecondRun_AppliesNothing()
    {
        await using var db = await TestDb.CreateAsync();
        var again = await db.Provider.GetRequiredService<Database>().MigrateAsync();
        Assert.Equal(0, again);
    }

    [Fact]
    public async Task Start_SecondSessionOnBusyCharger_IsAConflict()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Sessions.StartAsync(Build.Plug("F01", "s1"));
        await Assert.ThrowsAsync<ConflictException>(() => db.Sessions.StartAsync(Build.Plug("F01", "s2")));

        await db.Sessions.StopAsync("s1");
        var third = await db.Sessions.StartAsync(Build.Plug("F01", "s3"));
        Assert.Equal("active", third.Status);
    }

    [Fact]
    public async Task Start_CapsVehicleRateAtTheChargerRating_AndDefaultsFleetFloorToFull()
    {
        await using var db = await TestDb.CreateAsync();
        var s = await db.Sessions.StartAsync(Build.Plug("S01", "s1", kwh: 20) with { VehicleMaxKw = 11 });
        Assert.Equal(7.4, s.MaxKw);
        Assert.Equal(20_000, s.FloorWh);
    }

    public static TheoryData<StartSessionRequest> BadPlugIns => new()
    {
        Build.Plug("F01", "x", kwh: 0),
        Build.Plug("F01", "x", kwh: 500),
        Build.Plug("F01", "x", hours: -1),
        Build.Plug("F01", "x", hours: 24 * 8),
        Build.Plug("F01", "x", kwh: 10, floor: 11),
        Build.Plug("F01", "x") with { VehicleRef = " " },
        Build.Plug("F01", "x") with { VehicleMaxKw = 0 },
    };

    [Theory]
    [MemberData(nameof(BadPlugIns))]
    public async Task Start_InvalidRequest_IsRejectedWithReasons(StartSessionRequest request)
    {
        await using var db = await TestDb.CreateAsync();
        var e = await Assert.ThrowsAsync<ValidationException>(() => db.Sessions.StartAsync(request));
        Assert.NotEmpty(e.Errors);
    }

    [Fact]
    public async Task Start_UnknownCharger_IsNotFound()
    {
        await using var db = await TestDb.CreateAsync();
        await Assert.ThrowsAsync<NotFoundException>(() => db.Sessions.StartAsync(Build.Plug("Z99", "x")));
    }

    [Fact]
    public async Task Meter_ReplayedMessage_IsIdempotent_AndReusedIdWithNewValueConflicts()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Sessions.StartAsync(Build.Plug("F01", "s1"));
        var reading = new MeterReading("m-1", Times.Afternoon, 4.2);

        var first = await db.Sessions.RecordMeterAsync("s1", reading);
        var replay = await db.Sessions.RecordMeterAsync("s1", reading);

        Assert.False(first.Duplicate);
        Assert.True(replay.Duplicate);
        Assert.Equal(4200, replay.DeliveredWh);
        await Assert.ThrowsAsync<ConflictException>(() => db.Sessions.RecordMeterAsync("s1", reading with { EnergyKwh = 5 }));
    }

    [Fact]
    public async Task Meter_RunningBackwards_IsRejected_ButLateConsistentReadingsAreAccepted()
    {
        await using var db = await TestDb.CreateAsync();
        db.Clock.Now = Times.Afternoon.AddHours(2);
        await db.Sessions.StartAsync(Build.Plug("F01", "s1") with { PluggedInAt = Times.Afternoon });
        await db.Sessions.RecordMeterAsync("s1", new MeterReading("m-2", Times.Afternoon.AddMinutes(60), 10));

        await Assert.ThrowsAsync<ValidationException>(() => db.Sessions.RecordMeterAsync("s1", new MeterReading("m-3", Times.Afternoon.AddMinutes(90), 9)));
        await Assert.ThrowsAsync<ValidationException>(() => db.Sessions.RecordMeterAsync("s1", new MeterReading("m-4", Times.Afternoon.AddMinutes(30), 11)));

        // A delayed reading from earlier that fits the curve is fine and does not lower the total.
        var late = await db.Sessions.RecordMeterAsync("s1", new MeterReading("m-5", Times.Afternoon.AddMinutes(30), 6));
        Assert.Equal(10_000, late.DeliveredWh);
    }

    [Fact]
    public async Task Meter_AfterStop_IsAConflict_AndTheDatabaseFreezesCompletedSessions()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Sessions.StartAsync(Build.Plug("F01", "s1"));
        await db.Sessions.StopAsync("s1");
        await Assert.ThrowsAsync<ConflictException>(() => db.Sessions.RecordMeterAsync("s1", new MeterReading("m-1", Times.Afternoon, 1)));

        await using var c = await db.OpenAsync();
        await using var cmd = c.CreateCommand();
        cmd.CommandText = "UPDATE sessions SET delivered_wh = 99 WHERE id = 's1'";
        var e = await Assert.ThrowsAsync<SqliteException>(() => cmd.ExecuteNonQueryAsync());
        Assert.Contains("frozen", e.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Replan_VersionsPlans_AndPlansOnlyTheEnergyStillNeeded()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Sessions.StartAsync(Build.Plug("F01", "s1", kwh: 30));
        var v1 = await db.Planning.ReplanAsync("calderbrook");
        await db.Sessions.RecordMeterAsync("s1", new MeterReading("m-1", Times.Afternoon, 12));
        var v2 = await db.Planning.ReplanAsync("calderbrook", "least-laxity");

        Assert.Equal(1, v1.Version);
        Assert.Equal(2, v2.Version);
        Assert.Equal(30.0, v1.Report.DeliveredKwh, 1);
        Assert.Equal(18.0, v2.Report.DeliveredKwh, 1);
        Assert.Equal("least-laxity", v2.Strategy);
    }

    [Fact]
    public async Task Plans_AreImmutableInTheDatabase()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Planning.ReplanAsync("calderbrook");
        await using var c = await db.OpenAsync();
        await using var cmd = c.CreateCommand();
        cmd.CommandText = "UPDATE plans SET strategy = 'edited'";
        await Assert.ThrowsAsync<SqliteException>(() => cmd.ExecuteNonQueryAsync());
    }

    [Fact]
    public async Task Setpoint_FollowsIdlePlanAndFallbackRules()
    {
        await using var db = await TestDb.CreateAsync();
        Assert.Equal("idle", (await db.Planning.SetpointAsync("F02")).Source);

        await db.Sessions.StartAsync(Build.Plug("F02", "s1", kwh: 40, hours: 3));
        var noPlan = await db.Planning.SetpointAsync("F02");
        Assert.Equal("fallback:no-plan", noPlan.Source);
        Assert.Equal(120.0 / 14, noPlan.LimitKw, 2);

        await db.Planning.ReplanAsync("calderbrook");
        var planned = await db.Planning.SetpointAsync("F02");
        Assert.Equal("plan", planned.Source);
        Assert.InRange(planned.LimitKw, 0, 22);

        db.Clock.Now = Times.Afternoon.AddHours(2);
        Assert.Equal("fallback:stale-plan", (await db.Planning.SetpointAsync("F02")).Source);
    }

    [Fact]
    public async Task Compare_RunsEveryStrategyOnLiveState()
    {
        await using var db = await TestDb.CreateAsync();
        await db.Sessions.StartAsync(Build.Plug("F01", "s1"));
        await db.Sessions.StartAsync(Build.Plug("S01", "s2", kwh: 20, priority: Priority.Staff));
        var comparison = await db.Planning.CompareAsync("calderbrook");

        Assert.Equal(2, comparison.Sessions);
        Assert.Equal(StrategyCatalogue.All.Select(s => s.Name), comparison.Reports.Select(r => r.Strategy));
    }

    [Fact]
    public async Task FlexEvent_LowersHeadroomForThePlan_AndDuplicateIdConflicts()
    {
        await using var db = await TestDb.CreateAsync();
        var flex = new FlexEvent("dno-1", Times.Afternoon.AddMinutes(50), Times.Afternoon.AddMinutes(170), 90, 450m);
        await db.Planning.AddFlexEventAsync("calderbrook", flex, db.Replans);
        var (problem, flexSlots) = await db.Planning.BuildProblemAsync("calderbrook");

        Assert.True(flexSlots[2] && flexSlots[5] && !flexSlots[1] && !flexSlots[6]);
        Assert.True(problem.SiteHeadroomKw[3] <= 90);
        await Assert.ThrowsAsync<ConflictException>(() => db.Planning.AddFlexEventAsync("calderbrook", flex, db.Replans));
        await Assert.ThrowsAsync<ValidationException>(() => db.Planning.AddFlexEventAsync("calderbrook", flex with { Id = "bad", To = flex.From }, db.Replans));
    }

    [Fact]
    public void ReplanRequests_CoalesceBurstsPerSite()
    {
        var q = new ReplanRequests();
        for (var i = 0; i < 50; i++)
        {
            q.Request("calderbrook");
        }

        q.Request("other");
        Assert.Equal(51, q.Requested);
        Assert.Equal(49, q.Coalesced);
    }
}
