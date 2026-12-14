using WardWatch.Domain;

namespace WardWatch.Tests;

public class EngineTests
{
    private static readonly DateTimeOffset T0 = new(2026, 12, 14, 8, 0, 0, TimeSpan.Zero);

    private static readonly Vitals Medium = new(23, 95, false, 108, 95, Consciousness.Alert, 37.0m); // 2+1+0+1+1 = 5

    private static readonly Vitals High = new(26, 91, true, 95, 125, Consciousness.Alert, 38.5m); // 3+3+2+2+2+1 = 13

    private static (WardEngine Engine, string Patient) Ward(EngineSettings? settings = null)
    {
        var engine = new WardEngine(settings ?? EngineSettings.Default);
        engine.Admit("P1", "AMU", "B1", "AB", Spo2Scale.Scale1, T0);
        return (engine, "P1");
    }

    private static Observation Obs(string id, DateTimeOffset at, Vitals vitals, string patient = "P1") => new(id, patient, at, vitals, "test");

    [Fact]
    public void MediumScore_RaisesAlertToWardDoctor_WithThirtyMinuteDeadline()
    {
        var (engine, p) = Ward();
        var result = engine.Record(Obs("m1", T0, Medium), T0);

        Assert.Equal(RecordStatus.Accepted, result.Status);
        var raised = Assert.Single(result.Events.OfType<AlertChanged>());
        Assert.Equal(AlertChange.Raised, raised.Change);
        Assert.Equal(Responder.WardDoctor, raised.Alert.Tier);
        Assert.Equal(T0.AddMinutes(30), raised.Alert.DueAt);
        Assert.Equal(T0.AddHours(1), engine.Get(p).NextDueAt);
    }

    [Fact]
    public void UnacknowledgedAlert_ClimbsTheLadder_ThenRenotifiesAtTheTop()
    {
        var (engine, _) = Ward();
        engine.Record(Obs("m1", T0, High), T0);

        var tiers = new List<Responder>();
        var now = T0;
        for (var i = 0; i < 3; i++)
        {
            now = now.AddMinutes(10);
            var e = Assert.Single(engine.Tick(now).OfType<AlertChanged>(), a => a.Alert.IsClinical);
            Assert.Equal(AlertChange.Escalated, e.Change);
            tiers.Add(e.Alert.Tier);
        }

        Assert.Equal([Responder.MedicalRegistrar, Responder.MedicalRegistrar, Responder.MedicalRegistrar], tiers);
        Assert.Equal(3, engine.ActiveAlerts().Single(a => a.IsClinical).Escalations);
    }

    [Fact]
    public void Tick_BeforeDeadline_DoesNothing()
    {
        var (engine, _) = Ward();
        engine.Record(Obs("m1", T0, Medium), T0);
        Assert.Empty(engine.Tick(T0.AddMinutes(29)));
    }

    [Fact]
    public void Acknowledge_NeedsTheAlertsTier()
    {
        var (engine, _) = Ward();
        var alert = engine.Record(Obs("m1", T0, Medium), T0).Events.OfType<AlertChanged>().Single().Alert;

        var ex = Assert.Throws<DomainException>(() => engine.Acknowledge(alert.Id, Responder.NurseInCharge, "nic", T0));
        Assert.Equal(DomainErrorKind.Forbidden, ex.Kind);

        var ack = engine.Acknowledge(alert.Id, Responder.WardDoctor, "dr", T0.AddMinutes(5));
        Assert.Equal(AlertStatus.Acknowledged, ack.Alert.Status);
        Assert.Equal(T0.AddMinutes(65), ack.Alert.DueAt);
    }

    [Fact]
    public void AcknowledgedButNotReviewed_ReopensOneTierUp()
    {
        var (engine, _) = Ward();
        var alert = engine.Record(Obs("m1", T0, Medium), T0).Events.OfType<AlertChanged>().Single().Alert;
        engine.Acknowledge(alert.Id, Responder.WardDoctor, "dr", T0.AddMinutes(5));

        var e = engine.Tick(T0.AddMinutes(65)).OfType<AlertChanged>().Single();
        Assert.Equal(AlertChange.ReviewMissed, e.Change);
        Assert.Equal(AlertStatus.Open, e.Alert.Status);
        Assert.Equal(Responder.Outreach, e.Alert.Tier);
    }

    [Fact]
    public void Resolve_RequiresAcknowledgementAndANote()
    {
        var (engine, _) = Ward();
        var alert = engine.Record(Obs("m1", T0, Medium), T0).Events.OfType<AlertChanged>().Single().Alert;

        Assert.Equal(DomainErrorKind.Conflict, Assert.Throws<DomainException>(() => engine.Resolve(alert.Id, Responder.WardDoctor, "dr", "Seen, sepsis six started", T0)).Kind);
        engine.Acknowledge(alert.Id, Responder.WardDoctor, "dr", T0);
        Assert.Equal(DomainErrorKind.Invalid, Assert.Throws<DomainException>(() => engine.Resolve(alert.Id, Responder.WardDoctor, "dr", "ok", T0)).Kind);

        var done = engine.Resolve(alert.Id, Responder.WardDoctor, "dr", "Seen, sepsis six started", T0.AddMinutes(20));
        Assert.Equal(AlertStatus.Resolved, done.Alert.Status);
        Assert.DoesNotContain(engine.ActiveAlerts(), a => a.IsClinical);
    }

    [Fact]
    public void WorseningScore_UpgradesTheOpenAlert_AndResetsTheClock()
    {
        var (engine, _) = Ward();
        var first = engine.Record(Obs("m1", T0, Medium), T0).Events.OfType<AlertChanged>().Single().Alert;
        engine.Acknowledge(first.Id, Responder.WardDoctor, "dr", T0.AddMinutes(5));

        var up = engine.Record(Obs("m2", T0.AddMinutes(40), High), T0.AddMinutes(40)).Events.OfType<AlertChanged>().Single();
        Assert.Equal(AlertChange.Upgraded, up.Change);
        Assert.Equal(first.Id, up.Alert.Id);
        Assert.Equal(ClinicalRisk.High, up.Alert.Risk);
        Assert.Equal(AlertStatus.Open, up.Alert.Status);
        Assert.Equal(Responder.Outreach, up.Alert.Tier);
        Assert.Equal(T0.AddMinutes(50), up.Alert.DueAt);
    }

    [Fact]
    public void ImprovingScore_NeverClosesAnAlertOnItsOwn()
    {
        var (engine, _) = Ward();
        engine.Record(Obs("m1", T0, Medium), T0);
        var r = engine.Record(Obs("m2", T0.AddMinutes(30), Vitals.Normal), T0.AddMinutes(30));

        Assert.Empty(r.Events.OfType<AlertChanged>());
        var open = engine.ActiveAlerts().Single(a => a.IsClinical);
        Assert.Equal(0, open.Score);
        Assert.Equal(AlertStatus.Open, open.Status);
    }

    [Fact]
    public void DuplicateMessage_IsIgnored_ConflictingResend_IsRefused()
    {
        var (engine, _) = Ward();
        engine.Record(Obs("m1", T0, Medium), T0);

        Assert.Equal(RecordStatus.Duplicate, engine.Record(Obs("m1", T0, Medium), T0.AddMinutes(1)).Status);
        Assert.Equal(RecordStatus.Conflict, engine.Record(Obs("m1", T0, High), T0.AddMinutes(1)).Status);
        Assert.Single(engine.ActiveAlerts());
    }

    [Fact]
    public void LateArrivingSet_IsChartedButNeverAlerts()
    {
        var (engine, p) = Ward();
        engine.Record(Obs("m2", T0.AddHours(1), Vitals.Normal), T0.AddHours(1));
        var late = engine.Record(Obs("m1", T0.AddMinutes(30), High), T0.AddHours(1).AddMinutes(5));

        Assert.Equal(RecordStatus.Late, late.Status);
        Assert.False(late.Events.OfType<ObservationScored>().Single().Current);
        Assert.Empty(engine.ActiveAlerts());
        Assert.Equal(0, engine.Get(p).LatestScore!.Total);
    }

    [Theory]
    [InlineData(5, "future")]
    [InlineData(-25 * 60, "hours old")]
    public void TimestampsOutsideTheWindow_AreRejected(int minutesFromNow, string expected)
    {
        var (engine, _) = Ward();
        var now = T0.AddHours(30);
        var r = engine.Record(Obs("m1", now.AddMinutes(minutesFromNow), Vitals.Normal), now);
        Assert.Equal(RecordStatus.Rejected, r.Status);
        Assert.Contains(r.Errors, e => e.Contains(expected, StringComparison.Ordinal));
    }

    [Fact]
    public void UnknownPatient_IsReported()
    {
        var (engine, _) = Ward();
        Assert.Equal(RecordStatus.UnknownPatient, engine.Record(Obs("m1", T0, Vitals.Normal, "P9"), T0).Status);
    }

    [Fact]
    public void RisingTrend_AlertsTheNurseInCharge_BeforeTheScoreReachesMedium()
    {
        var (engine, _) = Ward();
        engine.Record(Obs("m1", T0, Vitals.Normal), T0);
        var rising = new Vitals(21, 95, false, 125, 95, Consciousness.Alert, 36.8m); // 2 + 1 + 1 = 4, no single red
        var e = engine.Record(Obs("m2", T0.AddHours(4), rising), T0.AddHours(4)).Events.OfType<AlertChanged>().Single();

        Assert.Equal(AlertReason.RisingTrend, e.Alert.Reason);
        Assert.Equal(Responder.NurseInCharge, e.Alert.Tier);
    }

    [Fact]
    public void RisingTrend_CanBeSwitchedOff()
    {
        var (engine, _) = Ward(EngineSettings.Default with { TrendAlerts = false });
        engine.Record(Obs("m1", T0, Vitals.Normal), T0);
        var r = engine.Record(Obs("m2", T0.AddHours(4), new Vitals(21, 95, false, 125, 95, Consciousness.Alert, 36.8m)), T0.AddHours(4));
        Assert.Empty(r.Events.OfType<AlertChanged>());
    }

    [Fact]
    public void OverdueSet_RaisesAlert_ThatAFreshSetClears()
    {
        var (engine, _) = Ward();
        engine.Record(Obs("m1", T0, Medium), T0);
        var resolve = engine.ActiveAlerts().Single();
        engine.Acknowledge(resolve.Id, Responder.WardDoctor, "dr", T0.AddMinutes(1));
        engine.Resolve(resolve.Id, Responder.WardDoctor, "dr", "Reviewed, fluids prescribed", T0.AddMinutes(2));

        // Hourly obs for a score of 5; grace is a quarter of the interval (15 min).
        Assert.DoesNotContain(engine.Tick(T0.AddMinutes(74)).OfType<AlertChanged>(), e => e.Alert.Reason == AlertReason.OverdueObservations);
        var overdue = engine.Tick(T0.AddMinutes(75)).OfType<AlertChanged>().Single();
        Assert.Equal(AlertReason.OverdueObservations, overdue.Alert.Reason);
        Assert.Equal(Responder.RegisteredNurse, overdue.Alert.Tier);

        var fresh = engine.Record(Obs("m2", T0.AddMinutes(80), Vitals.Normal), T0.AddMinutes(80));
        Assert.Contains(fresh.Events.OfType<AlertChanged>(), e => e.Change == AlertChange.Resolved && e.Alert.Reason == AlertReason.OverdueObservations);
    }

    [Fact]
    public void PartialSet_DoesNotSatisfyTheSchedule()
    {
        var (engine, p) = Ward();
        engine.Record(Obs("m1", T0, Vitals.Normal), T0);
        var due = engine.Get(p).NextDueAt;
        engine.Record(Obs("m2", T0.AddHours(2), new Vitals(16, null, null, null, 70, null, null)), T0.AddHours(2));
        Assert.Equal(due, engine.Get(p).NextDueAt);
    }

    [Fact]
    public void Scale2_OnlyADoctorCanPrescribe_AndItRescoresTheCurrentSet()
    {
        var (engine, p) = Ward();
        var copd = new Vitals(19, 90, true, 130, 80, Consciousness.Alert, 36.8m);
        engine.Record(Obs("m1", T0, copd), T0);
        Assert.Equal(ClinicalRisk.Medium, engine.Get(p).LatestScore!.Risk);

        Assert.Equal(DomainErrorKind.Forbidden, Assert.Throws<DomainException>(() => engine.SetScale(p, Spo2Scale.Scale2, Responder.NurseInCharge, "nic", T0)).Kind);
        var events = engine.SetScale(p, Spo2Scale.Scale2, Responder.WardDoctor, "dr", T0.AddMinutes(5));
        Assert.IsType<ScaleChanged>(events[0]);
        Assert.Equal(ClinicalRisk.Low, engine.Get(p).LatestScore!.Risk);
        Assert.Equal(Spo2Scale.Scale2, engine.Get(p).Scale);
    }

    [Fact]
    public void Admit_RefusesAnOccupiedBed()
    {
        var (engine, _) = Ward();
        Assert.Equal(DomainErrorKind.Conflict, Assert.Throws<DomainException>(() => engine.Admit("P2", "AMU", "B1", "CD", Spo2Scale.Scale1, T0)).Kind);
    }

    [Fact]
    public void Board_PutsTheSickestPatientFirst_AndSortsBedsNaturally()
    {
        var engine = new WardEngine(EngineSettings.Default);
        foreach (var bed in new[] { "B10", "B2", "B1" })
        {
            engine.Admit($"P-{bed}", "AMU", bed, "XY", Spo2Scale.Scale1, T0);
            engine.Record(Obs($"m-{bed}", T0, bed == "B10" ? High : Vitals.Normal, $"P-{bed}"), T0);
        }

        var board = engine.Board("AMU", T0.AddMinutes(1));
        Assert.Equal(["B10", "B1", "B2"], board.Select(r => r.Bed));
    }

    [Fact]
    public void Discharge_ClosesEveryActiveAlert()
    {
        var (engine, p) = Ward();
        engine.Record(Obs("m1", T0, High), T0);
        var events = engine.Discharge(p, "nic", T0.AddHours(1));
        Assert.All(events.OfType<AlertChanged>(), e => Assert.Equal(AlertStatus.Resolved, e.Alert.Status));
        Assert.Empty(engine.ActiveAlerts());
    }

    [Fact]
    public void Simulation_IsDeterministic_AndScale2CutsAlertBurden()
    {
        var admissions = WardSimulation.Admissions(11, 12, 14);
        var policies = WardSimulation.Policies;
        var a = WardSimulation.Run(policies[0], admissions, 11, 14);
        var b = WardSimulation.Run(policies[0], admissions, 11, 14);
        Assert.Equal(a, b);

        var scale1 = WardSimulation.Run(policies.Single(x => !x.UseScale2), admissions, 11, 14);
        Assert.True(scale1.ClinicalAlertsPer100BedDays > a.ClinicalAlertsPer100BedDays * 3);
    }
}
