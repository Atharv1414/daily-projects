using Microsoft.Data.Sqlite;
using WardWatch.Application.Services;
using WardWatch.Domain;

namespace WardWatch.Tests;

public class PersistenceTests
{
    private static readonly Vitals High = new(26, 91, true, 95, 125, Consciousness.Alert, 38.5m);

    private static Observation Obs(string id, DateTimeOffset at, Vitals v, string patient = "P1") => new(id, patient, at, v, "test");

    [Fact]
    public async Task Restart_RebuildsAlertsSchedulesAndDuplicateDetection()
    {
        using var first = await TestDb.CreateAsync();
        await first.Service.AdmitAsync(new AdmitRequest("P1", "AMU", "B1", "AB"));
        await first.Service.RecordAsync(Obs("m1", TestDb.T0, High));
        first.Clock.Advance(TimeSpan.FromMinutes(10));
        await first.Service.TickAsync();

        using var second = await TestDb.CreateAsync(first.Path, first.Clock);
        var row = Assert.Single(await second.Service.BoardAsync("AMU"));
        var alert = Assert.Single(row.Alerts);
        Assert.Equal(Responder.MedicalRegistrar, alert.Tier);
        Assert.Equal(1, alert.Escalations);
        Assert.Equal(13, row.Score);

        var again = await second.Service.RecordAsync(Obs("m1", TestDb.T0, High));
        Assert.Equal(RecordStatus.Duplicate, again.Status);

        // New alerts after a restart never reuse an id.
        await second.Service.AdmitAsync(new AdmitRequest("P2", "AMU", "B2", "CD"));
        await second.Service.RecordAsync(Obs("m2", second.Clock.GetUtcNow(), High, "P2"));
        var ids = (await second.Service.BoardAsync("AMU")).SelectMany(r => r.Alerts).Where(a => a.IsClinical).Select(a => a.Id).ToList();
        Assert.Equal(ids.Count, ids.Distinct().Count());
    }

    [Fact]
    public async Task AlertHistory_RecordsEveryChange_InOrder()
    {
        using var db = await TestDb.CreateAsync();
        await db.Service.AdmitAsync(new AdmitRequest("P1", "AMU", "B1", "AB"));
        await db.Service.RecordAsync(Obs("m1", TestDb.T0, High));
        var id = (await db.Service.BoardAsync("AMU")).Single().Alerts.Single().Id;
        db.Clock.Advance(TimeSpan.FromMinutes(11));
        await db.Service.TickAsync();
        await db.Service.AcknowledgeAsync(id, Responder.MedicalRegistrar, "reg");
        await db.Service.ResolveAsync(id, Responder.MedicalRegistrar, "reg", "Reviewed: sepsis, antibiotics given, HDU referral");

        var history = await db.Store.AlertHistoryAsync(id);
        Assert.Equal(["Raised", "Escalated", "Acknowledged", "Resolved"], history.Select(h => h.Change));
    }

    [Fact]
    public async Task ChartRows_AreImmutable_AtTheDatabaseLevel()
    {
        using var db = await TestDb.CreateAsync();
        await db.Service.AdmitAsync(new AdmitRequest("P1", "AMU", "B1", "AB"));
        await db.Service.RecordAsync(Obs("m1", TestDb.T0, Vitals.Normal));

        await using var connection = await db.Database.OpenAsync();
        await using var cmd = connection.CreateCommand();
        cmd.CommandText = "UPDATE observations SET score = 0";
        var ex = await Assert.ThrowsAsync<SqliteException>(() => cmd.ExecuteNonQueryAsync());
        Assert.Contains("immutable", ex.Message, StringComparison.Ordinal);

        cmd.CommandText = "DELETE FROM observations";
        await Assert.ThrowsAsync<SqliteException>(() => cmd.ExecuteNonQueryAsync());
    }

    [Fact]
    public async Task Discharge_FreesTheBed_AndClosesAlerts()
    {
        using var db = await TestDb.CreateAsync();
        await db.Service.AdmitAsync(new AdmitRequest("P1", "AMU", "B1", "AB"));
        await db.Service.RecordAsync(Obs("m1", TestDb.T0, High));
        await db.Service.DischargeAsync("P1", Responder.NurseInCharge, "nic");
        await db.Service.AdmitAsync(new AdmitRequest("P2", "AMU", "B1", "CD"));

        using var reloaded = await TestDb.CreateAsync(db.Path, db.Clock);
        var row = Assert.Single(await reloaded.Service.BoardAsync("AMU"));
        Assert.Equal("P2", row.PatientId);
        Assert.Empty(row.Alerts);
    }

    [Fact]
    public async Task AdmitValidation_RejectsNamesOnTheBoard()
    {
        using var db = await TestDb.CreateAsync();
        var ex = await Assert.ThrowsAsync<WardWatch.Application.ValidationException>(() => db.Service.AdmitAsync(new AdmitRequest("P1", "AMU", "B1", "Jane Smith")));
        Assert.Contains(ex.Errors, e => e.Contains("initials", StringComparison.Ordinal));
    }

    [Fact]
    public async Task ResponseAudit_ReportsMinutesToAcknowledge()
    {
        using var db = await TestDb.CreateAsync();
        await db.Service.AdmitAsync(new AdmitRequest("P1", "AMU", "B1", "AB"));
        await db.Service.RecordAsync(Obs("m1", TestDb.T0, High));
        var id = (await db.Service.BoardAsync("AMU")).Single().Alerts.Single().Id;
        db.Clock.Advance(TimeSpan.FromMinutes(7));
        await db.Service.AcknowledgeAsync(id, Responder.Outreach, "ccot");

        var row = Assert.Single(await db.Store.ResponseAuditAsync("AMU"));
        Assert.Equal(ClinicalRisk.High, row.Risk);
        Assert.Equal(7.0, row.MedianMinutesToAcknowledge!.Value, 1);
    }

    [Fact]
    public async Task EventHub_StreamsOnlyTheSubscribedWard()
    {
        using var db = await TestDb.CreateAsync();
        using var sub = db.Hub.Subscribe("AMU");
        await db.Service.AdmitAsync(new AdmitRequest("P1", "AMU", "B1", "AB"));
        await db.Service.AdmitAsync(new AdmitRequest("P2", "CCU", "B1", "CD"));
        await db.Service.RecordAsync(Obs("m1", TestDb.T0, High));
        await db.Service.RecordAsync(Obs("m2", TestDb.T0, High, "P2"));

        var received = new List<WardEvent>();
        while (sub.Reader.TryRead(out var e))
        {
            received.Add(e);
        }

        Assert.Equal(2, received.Count);
        Assert.All(received, e => Assert.Equal("P1", e.PatientId));
    }
}
