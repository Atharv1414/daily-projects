using PolicyStore.Domain;

namespace PolicyStore.Tests;

public class MoneyAndRatingTests
{
    [Theory]
    [InlineData(10.005, 1001)]
    [InlineData(-10.005, -1001)]
    [InlineData(0.004, 0)]
    public void FromPounds_RoundsHalfAwayFromZero(double pounds, long pence) =>
        Assert.Equal(pence, Money.FromPounds((decimal)pounds).Pence);

    [Fact]
    public void ToString_UsesSterling() => Assert.Equal("£1,234.50", Money.FromPounds(1234.5m).ToString());

    [Theory]
    [InlineData("ls62ab", "LS6 2AB", true)]
    [InlineData(" sw1a  1aa ", "SW1A 1AA", true)]
    [InlineData("EC1A1BB", "EC1A 1BB", true)]
    [InlineData("ABC", "ABC", false)]
    [InlineData("QQ1 1AA", "QQ1 1AA", false)]
    public void Postcodes_AreNormalisedAndValidated(string raw, string normalised, bool valid)
    {
        var postcode = RiskAddress.NormalisePostcode(raw);
        Assert.Equal(normalised, postcode);
        Assert.Equal(valid, !Samples.Risk(postcode).Validate(2026).Any());
    }

    [Fact]
    public void Rate_IsDeterministicAndExplainsEveryStep()
    {
        var a = PremiumCalculator.Rate(Samples.Risk(), Samples.Cover(), 3, RateTable.Current);
        var b = PremiumCalculator.Rate(Samples.Risk(), Samples.Cover(), 3, RateTable.Current);
        Assert.Equal(a.Gross, b.Gross);
        Assert.Equal(a.Net, a.Steps[^1].Running);
        Assert.Equal(a.Net + a.Ipt, a.Gross);
        Assert.Equal(a.Net.Times(0.12m), a.Ipt);
    }

    [Fact]
    public void Rate_MoreNoClaimsYearsNeverCostsMore()
    {
        var previous = long.MaxValue;
        for (var years = 0; years <= 9; years++)
        {
            var gross = PremiumCalculator.Rate(Samples.Risk(), Samples.Cover(), years, RateTable.Current).Gross.Pence;
            Assert.True(gross <= previous, $"{years} years cost more than {years - 1}");
            previous = gross;
        }
    }

    [Fact]
    public void Rate_AppliesMinimumPremium()
    {
        var tiny = PremiumCalculator.Rate(Samples.Risk("IV2 3HQ"), Samples.Cover(buildings: 0, contents: 10_000, excess: 1000), 9, RateTable.Current);
        Assert.Equal(RateTable.Current.MinimumNetPremium, tiny.Net);
        Assert.Contains(tiny.Steps, s => s.Description.StartsWith("Minimum premium", StringComparison.Ordinal));
    }

    [Theory]
    [InlineData(2_000_000, 1965, FloodRisk.Low, "high-net-worth")]
    [InlineData(30_000, 1965, FloodRisk.Low, "rebuild")]
    [InlineData(300_000, 2012, FloodRisk.High, "Flood Re")]
    public void Underwrite_DeclinesRisksOutsideAppetite(decimal buildings, int built, FloodRisk flood, string reason)
    {
        var result = PremiumCalculator.Underwrite(Samples.Risk(flood: flood, built: built), Samples.Cover(buildings: buildings), 0, RateTable.Current);
        Assert.False(result.Accepted);
        Assert.Contains(result.Reasons, r => r.Contains(reason, StringComparison.Ordinal));
    }

    [Fact]
    public void ProRata_HalfTermIsHalfThePremium()
    {
        var inception = new DateOnly(2027, 1, 1);
        var expiry = Term.ExpiryFor(inception);
        Assert.Equal(365, Term.DaysInclusive(inception, expiry));
        Assert.Equal(Money.FromPounds(200), Term.ProRata(Money.FromPounds(365), inception.AddDays(165), inception, expiry));
        Assert.Equal(Money.FromPounds(730), Term.ProRata(Money.FromPounds(730), inception, inception, expiry));
        Assert.Throws<ArgumentOutOfRangeException>(() => Term.ProRata(Money.FromPounds(1), expiry.AddDays(1), inception, expiry));
    }

    [Fact]
    public void IndexLinking_RoundsUpToNextThousand()
    {
        var linked = Samples.Cover(buildings: 300_000, contents: 0.01m + 40_000).IndexLinked(0.04m);
        Assert.Equal(Money.FromPounds(312_000), linked.BuildingsSumInsured);
        Assert.Equal(Money.FromPounds(42_000), linked.ContentsSumInsured);
    }
}

public class DecisionTests
{
    private static PolicyRuleException Refused(PolicyState state, IPolicyCommand command, DecisionContext? ctx = null) =>
        Assert.Throws<PolicyRuleException>(() => PolicyDecider.Decide(state, command, ctx ?? Samples.Ctx()));

    [Fact]
    public void Quote_ThenDeclineIsRecordedNotThrown()
    {
        var events = PolicyDecider.Decide(PolicyState.Empty, Samples.Quote(Samples.Cover(buildings: 2_000_000)), Samples.Ctx());
        var declined = Assert.IsType<QuoteDeclined>(Assert.Single(events));
        Assert.Equal(PolicyStatus.Declined, PolicyState.Fold(events).Status);
        Assert.NotEmpty(declined.Reasons);
    }

    [Fact]
    public void Quote_RejectsMinorsAndBadInput()
    {
        var minor = Samples.Quote() with { Holder = new PolicyHolder("Sam", Samples.Today.AddYears(-17), "s@example.co.uk") };
        Assert.Equal("invalid-quote", Refused(PolicyState.Empty, minor).Code);
        Assert.Equal("invalid-quote", Refused(PolicyState.Empty, Samples.Quote(Samples.Cover(excess: 333))).Code);
    }

    [Fact]
    public void Bind_RefusesExpiredQuoteAndFarInception()
    {
        var quoted = PolicyState.Fold(PolicyDecider.Decide(PolicyState.Empty, Samples.Quote(), Samples.Ctx()));
        Assert.Equal("quote-expired", Refused(quoted, new BindPolicy(Samples.Today.AddDays(40), PaymentPlan.Annual), Samples.Ctx(Samples.Ctx().Now.AddDays(31))).Code);
        Assert.Equal("inception-too-far", Refused(quoted, new BindPolicy(Samples.Today.AddDays(91), PaymentPlan.Annual)).Code);
        Assert.Equal("inception-in-past", Refused(quoted, new BindPolicy(Samples.Today.AddDays(-1), PaymentPlan.Annual)).Code);
    }

    [Fact]
    public void Adjust_ChargesProRataExtraPremium()
    {
        var live = Samples.Live();
        var halfway = Samples.Today.AddDays(182);
        var events = PolicyDecider.Decide(live, new AdjustCover(halfway, Samples.Cover(buildings: 450_000), null, "Loft conversion"), Samples.Ctx(Samples.Ctx().Now.AddDays(182)));
        var adjusted = Assert.IsType<CoverAdjusted>(Assert.Single(events));
        var difference = adjusted.NewAnnualPremium.Gross - live.AnnualPremium!.Gross;
        Assert.True(adjusted.Charge > Money.Zero);
        Assert.InRange(adjusted.Charge.Pence, (difference.Pence / 2) - 200, (difference.Pence / 2) + 200);
        Assert.False(adjusted.ChargeWaived);
    }

    [Fact]
    public void Adjust_WaivesChargesUnderFivePounds()
    {
        var live = Samples.Live();
        var nearEnd = Samples.Today.AddDays(360);
        var events = PolicyDecider.Decide(live, new AdjustCover(nearEnd, Samples.Cover(contents: 41_000), null, "New laptop"), Samples.Ctx(Samples.Ctx().Now.AddDays(360)));
        var adjusted = Assert.IsType<CoverAdjusted>(Assert.Single(events));
        Assert.True(adjusted.ChargeWaived);
        Assert.Equal(live.WrittenPremium, Samples.Apply(live, events).WrittenPremium);
    }

    [Fact]
    public void Adjust_CannotGoBehindAnEarlierChange()
    {
        var ctx = Samples.Ctx(Samples.Ctx().Now.AddDays(100));
        var live = Samples.Apply(Samples.Live(), PolicyDecider.Decide(Samples.Live(), new AdjustCover(Samples.Today.AddDays(100), Samples.Cover(contents: 60_000), null, "Gift"), ctx));
        Assert.Equal("before-last-change", Refused(live, new AdjustCover(Samples.Today.AddDays(90), Samples.Cover(contents: 20_000), null, "Oops"), ctx).Code);
        Assert.Equal("no-change", Refused(live, new AdjustCover(Samples.Today.AddDays(100), Samples.Cover(contents: 60_000), null, "Same"), ctx).Code);
    }

    [Fact]
    public void Claim_MustFallOnCoverAndMatchSections()
    {
        var live = Samples.Live();
        var later = Samples.Ctx(Samples.Ctx().Now.AddDays(30));
        Assert.Equal("no-cover-on-date", Refused(live, new NotifyClaim(Samples.Today.AddDays(-3), Peril.Storm, Money.FromPounds(500), "Before inception"), later).Code);
        Assert.Equal("not-covered", Refused(live, new NotifyClaim(Samples.Today.AddDays(10), Peril.AccidentalDamage, Money.FromPounds(500), "Spilt paint"), later).Code);
        Assert.Equal("loss-in-future", Refused(live, new NotifyClaim(Samples.Today.AddDays(45), Peril.Storm, Money.FromPounds(500), "Tomorrow"), later).Code);
    }

    [Theory]
    [InlineData(Peril.EscapeOfWater, 5_000, 4_400)]
    [InlineData(Peril.Storm, 5_000, 4_650)]
    [InlineData(Peril.Storm, 200, 0)]
    public void Settle_DeductsCompulsoryAndVoluntaryExcess(Peril peril, decimal loss, decimal paid)
    {
        var ctx = Samples.Ctx(Samples.Ctx().Now.AddDays(30));
        var live = Samples.Live();
        live = Samples.Apply(live, PolicyDecider.Decide(live, new NotifyClaim(Samples.Today.AddDays(20), peril, Money.FromPounds(3000), "Damage"), ctx));
        var settled = Assert.IsType<ClaimSettled>(Assert.Single(PolicyDecider.Decide(live, new SettleClaim(live.Claims[0].ClaimId, Money.FromPounds(loss)), ctx)));
        Assert.Equal(Money.FromPounds(paid), settled.Paid);
    }

    [Fact]
    public void Cancel_InCoolingOffRefundsEveryUnusedDay()
    {
        var live = Samples.Live();
        var ctx = Samples.Ctx(Samples.Ctx().Now.AddDays(5));
        var cancelled = Assert.IsType<PolicyCancelled>(Assert.Single(PolicyDecider.Decide(live, new CancelPolicy(Samples.Today.AddDays(5), "Changed mind"), ctx)));
        Assert.True(cancelled.CoolingOff);
        Assert.Equal(Money.Zero, cancelled.AdminFee);
        Assert.Equal(Term.ProRata(live.AnnualPremium!.Gross, Samples.Today.AddDays(5), Samples.Today, live.Expiry!.Value), cancelled.Refund);
    }

    [Fact]
    public void Cancel_AfterCoolingOffChargesFeeAndPaidClaimForfeitsRefund()
    {
        var ctx = Samples.Ctx(Samples.Ctx().Now.AddDays(60));
        var live = Samples.Live();
        var normal = Assert.IsType<PolicyCancelled>(Assert.Single(PolicyDecider.Decide(live, new CancelPolicy(Samples.Today.AddDays(60), "Sold"), ctx)));
        Assert.Equal(PolicyDecider.CancellationAdminFee, normal.AdminFee);

        live = Samples.Apply(live, PolicyDecider.Decide(live, new NotifyClaim(Samples.Today.AddDays(20), Peril.Theft, Money.FromPounds(800), "Bike"), ctx));
        Assert.Equal("open-claim", Refused(live, new CancelPolicy(Samples.Today.AddDays(60), "Sold"), ctx).Code);
        live = Samples.Apply(live, PolicyDecider.Decide(live, new SettleClaim(live.Claims[0].ClaimId, Money.FromPounds(900)), ctx));
        var afterClaim = Assert.IsType<PolicyCancelled>(Assert.Single(PolicyDecider.Decide(live, new CancelPolicy(Samples.Today.AddDays(60), "Sold"), ctx)));
        Assert.Equal(Money.Zero, afterClaim.Refund);
    }

    [Fact]
    public void Renew_StepsNcdAndIndexLinks()
    {
        var live = Samples.Live(ncd: 3);
        var ctx = Samples.Ctx(Samples.Ctx().Now.AddDays(350));
        Assert.Equal("outside-renewal-window", Refused(live, new RenewPolicy(), Samples.Ctx(Samples.Ctx().Now.AddDays(200))).Code);
        var clean = Assert.IsType<PolicyRenewed>(Assert.Single(PolicyDecider.Decide(live, new RenewPolicy(), ctx)));
        Assert.Equal(4, clean.NoClaimsYears);
        Assert.Equal(2, clean.Term);
        Assert.Equal(live.Expiry!.Value.AddDays(1), clean.Inception);
        Assert.Equal(Money.FromPounds(312_000), clean.Cover.BuildingsSumInsured);

        live = Samples.Apply(live, PolicyDecider.Decide(live, new NotifyClaim(Samples.Today.AddDays(30), Peril.Fire, Money.FromPounds(2000), "Kitchen"), ctx));
        live = Samples.Apply(live, PolicyDecider.Decide(live, new SettleClaim(live.Claims[0].ClaimId, Money.FromPounds(2500)), ctx));
        Assert.Equal(1, Assert.IsType<PolicyRenewed>(Assert.Single(PolicyDecider.Decide(live, new RenewPolicy(), ctx))).NoClaimsYears);
    }

    [Fact]
    public void CoverHistory_TracksAdjustmentsAndCancellation()
    {
        var ctx = Samples.Ctx(Samples.Ctx().Now.AddDays(100));
        var live = Samples.Live();
        live = Samples.Apply(live, PolicyDecider.Decide(live, new AdjustCover(Samples.Today.AddDays(100), Samples.Cover(ad: true), null, "Add AD"), ctx));
        live = Samples.Apply(live, PolicyDecider.Decide(live, new CancelPolicy(Samples.Today.AddDays(150), "Moved abroad"), Samples.Ctx(ctx.Now.AddDays(50))));
        Assert.False(live.CoverOn(Samples.Today.AddDays(99))!.Cover.AccidentalDamage);
        Assert.True(live.CoverOn(Samples.Today.AddDays(100))!.Cover.AccidentalDamage);
        Assert.NotNull(live.CoverOn(Samples.Today.AddDays(149)));
        Assert.Null(live.CoverOn(Samples.Today.AddDays(150)));
        Assert.Equal(PolicyStatus.Cancelled, live.Status);
    }
}
