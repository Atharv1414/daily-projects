using MobileRating.Domain;
using static MobileRating.Tests.Build;

namespace MobileRating.Tests;

public class NumberPlanTests
{
    [Theory]
    [InlineData("999", DestinationKind.Emergency)]
    [InlineData("112", DestinationKind.Emergency)]
    [InlineData("116123", DestinationKind.FreeToCaller)]
    [InlineData("0800 123 4567", DestinationKind.FreeToCaller)]
    [InlineData("07700 900123", DestinationKind.UkMobile)]
    [InlineData("+447700900123", DestinationKind.UkMobile)]
    [InlineData("00447700900123", DestinationKind.UkMobile)]
    [InlineData("07624123456", DestinationKind.UkMobile)]
    [InlineData("07012345678", DestinationKind.PersonalNumber)]
    [InlineData("(020) 7946-0000", DestinationKind.UkGeographic)]
    [InlineData("03001234567", DestinationKind.UkGeographic)]
    [InlineData("08445556666", DestinationKind.NonGeographic)]
    [InlineData("09065556666", DestinationKind.PremiumRate)]
    [InlineData("+33612345678", DestinationKind.InternationalZoneA)]
    [InlineData("+12125550100", DestinationKind.InternationalZoneA)]
    [InlineData("+919876543210", DestinationKind.InternationalZoneB)]
    [InlineData("12345", DestinationKind.Invalid)]
    [InlineData("07abc", DestinationKind.Invalid)]
    [InlineData("", DestinationKind.Invalid)]
    public void Classify_FollowsUkNumberingPlan(string dialled, DestinationKind expected) =>
        Assert.Equal(expected, NumberPlan.Classify(dialled).Kind);

    [Theory]
    [InlineData("08445556666", 0.07)]
    [InlineData("08715556666", 0.13)]
    [InlineData("09065556666", 3.60)]
    [InlineData("09115556666", 1.53)]
    public void Classify_ReturnsServiceChargeForUnbundledNumbers(string dialled, decimal perMinute) =>
        Assert.Equal(perMinute, NumberPlan.Classify(dialled).ServiceChargePerMinute);
}

public class RaterTests
{
    private static RatedEvent Rate(UsageEvent e, Subscriber s, CycleState state) => Rater.Rate(e, Plan(s.PlanCode), s, state);

    [Fact]
    public void UkCall_WithinAllowance_IsFreeAndConsumesSeconds()
    {
        var state = new CycleState();
        var r = Rate(Call("c1", 600), Sub(), state);
        Assert.Equal((600L, 0L, 0m, RatingOutcome.Rated), (r.FromAllowance, r.Chargeable, r.Charge, r.Outcome));
        Assert.Equal(600, state.VoiceSecondsUsed);
    }

    [Fact]
    public void UkCall_StraddlingAllowance_SplitsAndChargesPerSecondWithoutMinimum()
    {
        var state = new CycleState { VoiceSecondsUsed = 250 * 60 - 30 };
        var r = Rate(Call("c1", 45), Sub(), state);
        Assert.Equal(30, r.FromAllowance);
        Assert.Equal(15, r.Chargeable);
        Assert.Equal(0.1375m, r.Charge); // 15 s at 55p/min
    }

    [Fact]
    public void UkCall_FullyOutOfBundle_HasOneMinuteMinimum()
    {
        var state = new CycleState { VoiceSecondsUsed = 250 * 60 };
        Assert.Equal(0.55m, Rate(Call("c1", 5), Sub(), state).Charge);
    }

    [Fact]
    public void UnlimitedPlan_NeverChargesUkCalls()
    {
        var state = new CycleState();
        var r = Rate(Call("c1", 4 * 3600), Sub("KIT-UNL"), state);
        Assert.Equal(0m, r.Charge);
        Assert.Equal(4 * 3600, r.FromAllowance);
    }

    [Fact]
    public void Emergency_IsFree_EvenAbroadWithCapReached()
    {
        var state = new CycleState { CapReached = true, ChargesToDate = 5m };
        var r = Rate(Call("c1", 300, "112", "TH"), Sub(cap: 5m), state);
        Assert.Equal((RatingOutcome.Free, 0m), (r.Outcome, r.Total));
    }

    [Fact]
    public void Premium_IsBarredWithoutOptIn_AndCostsAccessPlusServiceWithIt()
    {
        var barred = Rate(Call("c1", 120, "09065556666"), Sub(), new CycleState());
        Assert.Equal(RatingOutcome.Barred, barred.Outcome);

        var allowed = Rate(Call("c2", 120, "09065556666"), Sub(premium: true), new CycleState());
        Assert.Equal(8.30m, allowed.Charge); // 2 min × (55p access + £3.60 service)
    }

    [Fact]
    public void EuDailyPass_ChargedOncePerUkCalendarDay()
    {
        var state = new CycleState();
        var s = Sub("KIT-5GB");
        // 22:30 and 23:15 UTC on 2 Oct are 23:30 and 00:15 BST: two different UK days.
        var first = Rate(Data("d1", 1000, "ES", new DateTimeOffset(2026, 10, 2, 21, 0, 0, TimeSpan.Zero)), s, state);
        var sameDay = Rate(Data("d2", 1000, "ES", new DateTimeOffset(2026, 10, 2, 22, 30, 0, TimeSpan.Zero)), s, state);
        var nextDay = Rate(Data("d3", 1000, "ES", new DateTimeOffset(2026, 10, 2, 23, 15, 0, TimeSpan.Zero)), s, state);
        Assert.Equal([2.25m, 0m, 2.25m], new[] { first.PassFee, sameDay.PassFee, nextDay.PassFee });
        Assert.Equal(2, state.EuPassDays.Count);
    }

    [Fact]
    public void EuRoamLikeHome_AddsSurchargeOnlyAboveFairUse()
    {
        var state = new CycleState();
        var s = Sub("KIT-30GB");
        var under = Rate(Data("d1", 15_000 * Rater.BytesPerMb, "FR"), s, state);
        var over = Rate(Data("d2", 1_000 * Rater.BytesPerMb, "FR", Oct2.AddHours(1)), s, state);
        Assert.Equal(0m, under.Charge);
        Assert.Equal(640 * 0.0035m, over.Charge); // 15,360 MB fair use; 640 MB over
    }

    [Fact]
    public void RestOfWorldData_IsRoundedUpToWholeKilobytes()
    {
        var r = Rate(Data("d1", 1, "US"), Sub("KIT-UNL"), new CycleState());
        Assert.Equal(1024, r.Chargeable);
        Assert.Equal(Rater.Money(1024 * 0.75m / Rater.BytesPerMb), r.Charge);
    }

    [Fact]
    public void SpendCap_TruncatesTheCrossingRecord_ThenBarsChargeableUsage()
    {
        var state = new CycleState { VoiceSecondsUsed = 250 * 60 };
        var s = Sub(cap: 1m);
        var crossing = Rate(Call("c1", 180), s, state); // £1.65 wanted
        var after = Rate(Call("c2", 60, "+33612345678", at: Oct2.AddMinutes(10)), s, state);
        var freephone = Rate(Call("c3", 60, "08001234567", at: Oct2.AddMinutes(20)), s, state);

        Assert.Equal((RatingOutcome.CappedPartial, 1m), (crossing.Outcome, crossing.Charge));
        Assert.Equal((RatingOutcome.Barred, 0m), (after.Outcome, after.Charge));
        Assert.Equal(RatingOutcome.Free, freephone.Outcome);
        Assert.Equal(1m, state.ChargesToDate);
    }

    [Fact]
    public void ZeroSpendCap_StillAllowsInclusiveUsage()
    {
        var state = new CycleState { TextsUsed = 249 };
        var s = Sub(cap: 0m);
        var inBundle = Rater.Rate(Text("t1"), Plan("KIT-BASIC"), s, state);
        var overBundle = Rater.Rate(Text("t2", at: Oct2.AddMinutes(1)), Plan("KIT-BASIC"), s, state);
        Assert.Equal(RatingOutcome.Rated, inBundle.Outcome);
        Assert.Equal((RatingOutcome.Barred, 0m), (overBundle.Outcome, overBundle.Charge));
    }

    [Theory]
    [InlineData(100, -1, 0, 100, 0)]
    [InlineData(100, 500, 450, 50, 50)]
    [InlineData(100, 500, 600, 0, 100)]
    [InlineData(0, 500, 0, 0, 0)]
    public void Split_DividesBetweenAllowanceAndCharge(long qty, long limit, long used, long fromAllowance, long chargeable) =>
        Assert.Equal((fromAllowance, chargeable), Rater.Split(qty, limit, used));

    [Fact]
    public void RandomisedSequences_AreDeterministicAndRespectCapsAndAllowances()
    {
        for (var seed = 0; seed < 60; seed++)
        {
            var rng = new Random(seed);
            var plan = PlanCatalogue.All[rng.Next(PlanCatalogue.All.Count)];
            var s = new Subscriber("447700900001", plan.Code, new DateOnly(2025, 1, 1), rng.Next(3) == 0 ? rng.Next(0, 30) : null, rng.Next(2) == 0);
            var events = Enumerable.Range(0, 200).Select(i => RandomEvent(rng, i)).ToList();

            var a = new CycleState();
            var b = new CycleState();
            var first = events.Select(e => Rater.Rate(e, plan, s, a)).ToList();
            var second = events.Select(e => Rater.Rate(e, plan, s, b)).ToList();

            Assert.Equal(first, second);
            Assert.All(first, r => Assert.True(r.Charge >= 0 && r.PassFee >= 0 && r.FromAllowance + r.Chargeable <= Math.Max(r.Quantity, Rater.RoundUp(r.Quantity, 1024))));
            if (s.SpendCap is { } cap)
            {
                Assert.True(first.Sum(r => r.Total) <= cap, $"seed {seed}: charges exceed cap");
            }

            if (!plan.Allowances.UnlimitedMinutes)
            {
                Assert.True(a.VoiceSecondsUsed <= plan.Allowances.Minutes * 60L);
            }

            Assert.Equal(first.Sum(r => r.Total), a.ChargesToDate);
        }
    }

    private static UsageEvent RandomEvent(Random rng, int i)
    {
        var at = Oct2.AddMinutes(i * 7);
        var country = new[] { "GB", "GB", "GB", "FR", "US" }[rng.Next(5)];
        var called = new[] { "07700900123", "02079460000", "08445556666", "09065556666", "+33612345678", "999", "08001234567" }[rng.Next(7)];
        return rng.Next(3) switch
        {
            0 => new UsageEvent("x", $"e{i}", "447700900001", UsageType.Voice, at, rng.Next(0, 3600), called, country),
            1 => new UsageEvent("x", $"e{i}", "447700900001", UsageType.Sms, at, 1, called, country),
            _ => new UsageEvent("x", $"e{i}", "447700900001", UsageType.Data, at, rng.NextInt64(0, 2_000 * Rater.BytesPerMb), null, country),
        };
    }
}

public class BillingDomainTests
{
    [Theory]
    [InlineData("2026-10-01", 14.00)]
    [InlineData("2025-03-09", 14.00)]
    [InlineData("2026-10-16", 7.23)]
    [InlineData("2026-10-31", 0.45)]
    [InlineData("2026-11-01", 0.00)]
    public void ProratedRental_IsByDay(string joined, decimal expected) =>
        Assert.Equal(expected, BillCalculator.ProratedRental(14m, DateOnly.Parse(joined, System.Globalization.CultureInfo.InvariantCulture), new BillingCycle(2026, 10)));

    [Fact]
    public void Bill_GroupsChargesSeparatesLateUsageAndShowsVatAsOneSixth()
    {
        var s = Sub("KIT-5GB");
        RatedEvent R(string id, ChargeCategory c, decimal charge, decimal pass = 0) =>
            new("x", id, s.Msisdn, Oct2, UsageType.Voice, c, 60, 0, 60, charge, pass, RatingOutcome.Rated, null);
        var october = new BillingCycle(2026, 10);
        var events = new List<BillableEvent>
        {
            new(R("1", ChargeCategory.International, 0.45m), october),
            new(R("2", ChargeCategory.International, 1.25m), october),
            new(R("3", ChargeCategory.EuRoaming, 0m, 2.25m), october),
            new(R("4", ChargeCategory.UkCalls, 0.55m), new BillingCycle(2026, 9)),
        };

        var bill = BillCalculator.Build(s, Plan("KIT-5GB"), october, events);

        Assert.Equal(["Kittiwake SIM-only 5GB", "International calls and texts", "Europe daily passes", "Late usage from 2026-09"], bill.Lines.Select(l => l.Description));
        Assert.Equal(12.50m, bill.Total);
        Assert.Equal(2.08m, bill.VatIncluded);
        Assert.Equal(1, bill.LateAdjustments);
    }

    [Theory]
    [InlineData("2026-09-30T23:30:00Z", "2026-10")] // 00:30 BST on 1 October
    [InlineData("2026-10-31T23:30:00Z", "2026-10")] // GMT again after 25 October
    [InlineData("2026-12-31T23:59:59Z", "2026-12")]
    public void BillingCycle_UsesUkLocalTime(string instant, string expected) =>
        Assert.Equal(expected, BillingCycle.For(DateTimeOffset.Parse(instant, System.Globalization.CultureInfo.InvariantCulture)).ToString());

    [Fact]
    public void BillingCycle_ParsesAndRollsOverYears()
    {
        Assert.Equal(new BillingCycle(2027, 1), BillingCycle.Parse("2026-12").Next());
        Assert.False(BillingCycle.TryParse("2026-13", out _));
        Assert.Throws<FormatException>(() => BillingCycle.Parse("Oct 2026"));
    }

    [Theory]
    [InlineData("07700900001", UsageType.Data, 10L, "msisdn")]
    [InlineData("447700900001", UsageType.Voice, -1L, "voice duration")]
    [InlineData("447700900001", UsageType.Voice, 5 * 3600L, "voice duration")]
    [InlineData("447700900001", UsageType.Sms, 0L, "sms quantity")]
    public void Validator_RejectsMalformedRecords(string msisdn, UsageType type, long quantity, string expected)
    {
        var e = new UsageEvent("msc", "1", msisdn, type, Oct2, quantity, type == UsageType.Data ? null : "07700900123", "GB");
        Assert.Contains(UsageValidator.Validate(e, TestDb.AfterOctober), m => m.StartsWith(expected, StringComparison.Ordinal));
    }

    [Fact]
    public void Validator_RejectsFutureRecordsAndMissingDestination()
    {
        var e = new UsageEvent("msc", "1", "447700900001", UsageType.Voice, TestDb.AfterOctober.AddHours(1), 10, null, "gb");
        var errors = UsageValidator.Validate(e, TestDb.AfterOctober);
        Assert.Equal(3, errors.Count);
    }
}
