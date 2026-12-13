using AdDecisioning.Domain;

namespace AdDecisioning.Tests;

public class LedgerAndPacingTests
{
    private static readonly DateTimeOffset T = Times.Evening;

    [Fact]
    public void Reservations_NeverExceedTheCap_UnderContention()
    {
        var ledger = new BudgetLedger();
        ledger.SetCap("l", 1_000);
        var granted = 0;
        Parallel.For(0, 16, worker =>
        {
            for (var i = 0; i < 500; i++)
            {
                if (ledger.TryReserve($"w{worker}-{i}", "l", T.AddMinutes(5)))
                {
                    Interlocked.Increment(ref granted);
                }
            }
        });

        Assert.Equal(1_000, granted);
        Assert.Equal((0L, 1_000L), ledger.Snapshot("l"));
    }

    [Fact]
    public void ConfirmedImpressionsMoveFromReservedToDelivered_AndExpiredOnesAreReleased()
    {
        var ledger = new BudgetLedger();
        ledger.SetCap("l", 3);
        Assert.True(ledger.TryReserve("a", "l", T.AddMinutes(5)));
        Assert.True(ledger.TryReserve("b", "l", T.AddMinutes(5)));
        Assert.True(ledger.TryReserve("c", "l", T.AddMinutes(1)));
        Assert.False(ledger.TryReserve("d", "l", T.AddMinutes(5)));

        Assert.Equal(ConfirmOutcome.Confirmed, ledger.Confirm("a", "l"));
        Assert.Equal(1, ledger.ReleaseExpired(T.AddMinutes(2)));
        Assert.Equal((1L, 1L), ledger.Snapshot("l"));
        Assert.True(ledger.TryReserve("d", "l", T.AddMinutes(5)));
    }

    [Fact]
    public void LateBeacon_StillCountsAsDelivered()
    {
        var ledger = new BudgetLedger();
        ledger.SetCap("l", 1);
        Assert.True(ledger.TryReserve("a", "l", T));
        ledger.ReleaseExpired(T);
        Assert.True(ledger.TryReserve("b", "l", T.AddMinutes(5)));

        // The first viewer's player was slow, but the ad did play: count it and accept the over-delivery.
        Assert.Equal(ConfirmOutcome.LateBeacon, ledger.Confirm("a", "l"));
        Assert.Equal(ConfirmOutcome.Confirmed, ledger.Confirm("b", "l"));
        Assert.Equal((2L, 0L), ledger.Snapshot("l"));
    }

    [Fact]
    public void DuplicateReservationKey_IsRefused()
    {
        var ledger = new BudgetLedger();
        Assert.True(ledger.TryReserve("k", "l", T.AddMinutes(1)));
        Assert.False(ledger.TryReserve("k", "l", T.AddMinutes(1)));
        Assert.Equal(1, ledger.OpenReservations);
    }

    [Fact]
    public void TrafficCurve_OneDayIsOneDayOfTraffic_AndPrimeTimeOutweighsNight()
    {
        var curve = TrafficCurve.UkStreaming;
        var day = new DateTimeOffset(2026, 12, 9, 0, 0, 0, TimeSpan.Zero);
        Assert.Equal(1.0, curve.Between(day, day.AddDays(1)), 9);
        Assert.True(curve.Between(day.AddHours(20), day.AddHours(21)) > 10 * curve.Between(day.AddHours(3), day.AddHours(4)));
        Assert.Throws<ArgumentException>(() => new TrafficCurve([1, 2, 3]));
    }

    [Fact]
    public void Pacing_ThrottlesAheadOfPlan_BoostsBehind_AndIsDeterministic()
    {
        var pacing = new PacingController(TrafficCurve.UkStreaming);
        var line = Build.Line("g", Tier.Guaranteed, goal: 70_000);
        var midweek = Build.Start.AddDays(3.5);
        var expected = 70_000 * pacing.Curve.Between(Build.Start, midweek) / pacing.Curve.Between(Build.Start, Build.End);

        var behind = pacing.Evaluate(line, (long)(expected * 0.5), midweek, "r");
        Assert.False(behind.Throttled);
        Assert.True(behind.Boost > 1.9);

        var ahead = Enumerable.Range(0, 1000).Select(i => pacing.Evaluate(line, (long)(expected * 1.6), midweek, $"r{i}")).ToList();
        var throttled = ahead.Count(v => v.Throttled);
        Assert.InRange(throttled, 500, 680);
        Assert.Equal(ahead[7], pacing.Evaluate(line, (long)(expected * 1.6), midweek, "r7"));
    }

    [Fact]
    public void Pacing_LeavesHouseLinesAlone()
    {
        var verdict = new PacingController(TrafficCurve.UkStreaming).Evaluate(Build.Line("h", Tier.House), 1_000_000, Times.Evening, "r");
        Assert.Equal(new PacingVerdict(false, 1.0, 1.0), verdict);
    }

    [Fact]
    public void StableHash_IsUniformEnough()
    {
        var buckets = new int[10];
        for (var i = 0; i < 20_000; i++)
        {
            buckets[(int)(StableHash.Unit($"req-{i}", "line") * 10)]++;
        }

        Assert.All(buckets, b => Assert.InRange(b, 1_800, 2_200));
    }

    [Fact]
    public void ShadowPrice_IsZeroWhenSupplyIsShort_AndRisesWhenTheLineWillSellOut()
    {
        var pricer = new ShadowPricer(TrafficCurve.UkStreaming);
        var line = Build.Line("s", Tier.Standard, cpm: 2000, goal: 1_000);
        var midweek = Build.Start.AddDays(3.5);
        for (var i = 0; i < 400; i++)
        {
            pricer.RecordEligible("s");
        }

        // ~400 eligible so far, ~400 more to come, 500 impressions left: no scarcity.
        Assert.Equal(0, pricer.ShadowPrice(line, 500, midweek));

        for (var i = 0; i < 3_600; i++)
        {
            pricer.RecordEligible("s");
        }

        // ~4,000 more to come for 500 impressions left: most of each impression's value is opportunity cost.
        var scarcity = pricer.Scarcity(line, 500, midweek);
        Assert.InRange(scarcity, 0.8, 0.95);
        Assert.Equal((long)(scarcity * 2000), pricer.ShadowPrice(line, 500, midweek));
        Assert.Equal(0, pricer.Scarcity(Build.Line("g", Tier.Guaranteed), 0, midweek));
    }
}
