using Screening.Domain;

namespace Screening.Tests;

public class MoneyAndAccountTests
{
    [Theory]
    [InlineData(1001, new long[] { 1, 1 })]
    [InlineData(10_000, new long[] { 3, 3, 3 })]
    [InlineData(7, new long[] { 5, 0, 2 })]
    public void Allocate_SharesAlwaysSumToTotal(long pence, long[] weights)
    {
        var shares = Money.Allocate(new Money(pence), weights);
        Assert.Equal(pence, shares.Sum(s => s.Pence));
        Assert.Equal(weights.Length, shares.Count);
    }

    [Fact]
    public void Allocate_RejectsAllZeroWeights() =>
        Assert.Throws<ArgumentException>(() => Money.Allocate(new Money(100), [0, 0]));

    [Fact]
    public void ToString_UsesPoundsWithThousandsSeparator() =>
        Assert.Equal("£12,345.60", Money.FromPounds(12_345.6m).ToString());

    [Theory]
    [InlineData("20-00-00", "12345678", "200000", "12345678")]
    [InlineData("20 00 00", "1234567", "200000", "01234567")]
    public void AccountRef_NormalisesTypedForms(string sort, string number, string expectedSort, string expectedNumber)
    {
        Assert.True(AccountRef.TryParse(sort, number, out var account, out _));
        Assert.Equal(new AccountRef(expectedSort, expectedNumber), account);
    }

    [Theory]
    [InlineData("20-00", "12345678")]
    [InlineData("20-00-0x", "12345678")]
    [InlineData("200000", "123")]
    [InlineData(null, "12345678")]
    public void AccountRef_RejectsMalformed(string? sort, string number) =>
        Assert.False(AccountRef.TryParse(sort, number, out _, out _));
}

public class PayeeNameMatcherTests
{
    [Theory]
    [InlineData("Jane Doe", "Jane Doe", CopOutcome.Match)]
    [InlineData("doe, jane", "Jane Doe", CopOutcome.Match)]
    [InlineData("Mrs Jane Doe", "Jane Doe", CopOutcome.Match)]
    [InlineData("Siobhán O'Neill", "Siobhan O Neill", CopOutcome.Match)]
    [InlineData("J Doe", "Jane Doe", CopOutcome.CloseMatch)]
    [InlineData("Jane Doe", "Jane Mary Doe", CopOutcome.CloseMatch)]
    [InlineData("Jnae Doe", "Jane Doe", CopOutcome.CloseMatch)]
    [InlineData("Kwame Okafor", "Jane Doe", CopOutcome.NoMatch)]
    [InlineData("HMRC", "Derek Price", CopOutcome.NoMatch)]
    public void Personal_Names(string typed, string holder, CopOutcome expected) =>
        Assert.Equal(expected, PayeeNameMatcher.Check(typed, AccountKind.Personal, holder, AccountKind.Personal).Outcome);

    [Theory]
    [InlineData("Holloway Builders", "Holloway Builders Ltd")]
    [InlineData("HOLLOWAY BUILDERS LIMITED", "Holloway Builders Ltd")]
    public void Business_LegalFormDoesNotMatter(string typed, string holder) =>
        Assert.Equal(CopOutcome.Match, PayeeNameMatcher.Check(typed, AccountKind.Business, holder, AccountKind.Business).Outcome);

    [Fact]
    public void PersonalPayeeOnBusinessAccount_IsAccountTypeMismatch_AndShowsName()
    {
        var result = PayeeNameMatcher.Check("Holloway Builders", AccountKind.Personal, "Holloway Builders Ltd", AccountKind.Business);
        Assert.Equal(CopOutcome.AccountTypeMismatch, result.Outcome);
        Assert.Equal("Holloway Builders Ltd", result.NameToShow);
    }

    [Fact]
    public void NoMatch_NeverRevealsTheHolderName()
    {
        var result = PayeeNameMatcher.Check("Kwame Okafor", AccountKind.Personal, "Jane Doe", AccountKind.Personal);
        Assert.Null(result.NameToShow);
    }

    [Fact]
    public void UnknownAccount_IsNotFound() =>
        Assert.Equal(CopOutcome.AccountNotFound, PayeeNameMatcher.Check("Jane Doe", AccountKind.Personal, null, AccountKind.Personal).Outcome);

    [Theory]
    [InlineData("MARTHA", "MARHTA", 0.9611)]
    [InlineData("DIXON", "DICKSONX", 0.8133)]
    [InlineData("ABC", "ABC", 1.0)]
    [InlineData("ABC", "XYZ", 0.0)]
    public void JaroWinkler_MatchesPublishedValues(string a, string b, double expected) =>
        Assert.Equal(expected, PayeeNameMatcher.JaroWinkler(a, b), 4);
}

public class RiskEngineTests
{
    private static readonly DateTimeOffset Noon = new(2026, 11, 10, 12, 0, 0, TimeSpan.Zero);
    private static readonly AccountRef Landlord = new("200000", "11111111");
    private static readonly AccountRef Stranger = new("300000", "22222222");
    private static readonly CopResult Match = new(CopOutcome.Match, 1, "Pat Landlord");

    /// <summary>A customer who has paid their landlord about £650 every few days for a month.</summary>
    private static CustomerProfile Habitual(bool vulnerable = false)
    {
        var profile = new CustomerProfile(1, vulnerable);
        for (var i = 0; i < 10; i++)
        {
            profile.Record(new PaymentEvent(Noon.AddDays(-30 + (3 * i)), Money.FromPounds(600 + (10 * i)), Landlord.Key), released: true);
        }

        return profile;
    }

    private static ScreeningInput Input(AccountRef payee, decimal pounds, CopResult? cop = null, string reference = "", bool newDevice = false, DateTimeOffset? at = null, bool mule = false, AccountKind holderKind = AccountKind.Personal) =>
        new(1, payee, Money.FromPounds(pounds), reference, PaymentChannel.Mobile, newDevice, at ?? Noon, cop ?? Match, mule, holderKind);

    [Fact]
    public void UsualPaymentToTrustedPayee_IsReleasedWithNoSignals()
    {
        var result = RiskEngine.Assess(Input(Landlord, 640), Habitual(), null);
        Assert.Equal(Decision.Release, result.Decision);
        Assert.Empty(result.Signals);
    }

    [Fact]
    public void SafeAccountScam_IsBlocked()
    {
        var cop = new CopResult(CopOutcome.NoMatch, 0.41, "Derek Price");
        var result = RiskEngine.Assess(Input(Stranger, 9_500, cop, "SAFE ACCOUNT", newDevice: true), Habitual(), null);
        Assert.Equal(Decision.Block, result.Decision);
        Assert.True(result.HasSignal(RiskEngine.Codes.CopNoMatch));
        Assert.True(result.HasSignal(RiskEngine.Codes.ScamReference));
        Assert.True(result.HasSignal(RiskEngine.Codes.NewDeviceNewPayee));
    }

    [Fact]
    public void ConfirmedMule_IsBlockedWhateverElseIsTrue()
    {
        var result = RiskEngine.Assess(Input(Landlord, 10, mule: true), Habitual(), null);
        Assert.Equal(Decision.Block, result.Decision);
    }

    [Fact]
    public void VulnerableCustomer_HasALowerHoldThreshold()
    {
        // New payee (15) + close match (12) + "deposit" (5) = 32: released normally, held for a vulnerable customer.
        var cop = new CopResult(CopOutcome.CloseMatch, 0.93, "Sam Seller");
        var input = Input(Stranger, 300, cop, "DEPOSIT");
        Assert.Equal(Decision.Release, RiskEngine.Assess(input, Habitual(), null).Decision);
        Assert.Equal(Decision.Hold, RiskEngine.Assess(input, Habitual(vulnerable: true), null).Decision);
    }

    [Fact]
    public void FanIn_CountsOnlyOtherCustomers_AndSkipsBusinesses()
    {
        var activity = new BeneficiaryActivity();
        foreach (var sender in new long[] { 2, 3, 4, 5, 1 })
        {
            activity.Record(Noon.AddHours(-2), sender);
        }

        Assert.Equal(4, activity.DistinctSenders(Noon, excluding: 1));
        var personal = RiskEngine.Assess(Input(Stranger, 200), Habitual(), activity);
        Assert.Contains(personal.Signals, s => s is { Code: RiskEngine.Codes.MuleFanIn, Points: 30 });
        var business = RiskEngine.Assess(Input(Stranger, 200, holderKind: AccountKind.Business), Habitual(), activity);
        Assert.False(business.HasSignal(RiskEngine.Codes.MuleFanIn));
    }

    [Fact]
    public void FanIn_ForgetsSendersAfter24Hours()
    {
        var activity = new BeneficiaryActivity();
        activity.Record(Noon.AddHours(-25), 2);
        activity.Record(Noon.AddHours(-1), 3);
        Assert.Equal(1, activity.DistinctSenders(Noon, excluding: 1));
    }

    [Fact]
    public void RisingPaymentsToOnePayee_RaiseEscalation()
    {
        var profile = Habitual();
        foreach (var (day, amount) in new[] { (5, 200m), (3, 450m) })
        {
            profile.Record(new PaymentEvent(Noon.AddDays(-day), Money.FromPounds(amount), Stranger.Key), released: true);
        }

        var result = RiskEngine.Assess(Input(Stranger, 900), profile, null);
        Assert.True(result.HasSignal(RiskEngine.Codes.Escalating));
    }

    [Fact]
    public void FourPaymentsInAnHour_RaiseVelocity()
    {
        var profile = Habitual();
        for (var i = 1; i <= 3; i++)
        {
            profile.Record(new PaymentEvent(Noon.AddMinutes(-10 * i), Money.FromPounds(50), Landlord.Key), released: true);
        }

        Assert.True(RiskEngine.Assess(Input(Landlord, 50), profile, null).HasSignal(RiskEngine.Codes.Velocity));
    }

    [Fact]
    public void NightTime_UsesUkClock_IncludingBritishSummerTime()
    {
        // 23:30 UTC in July is 00:30 BST (night); 23:30 UTC in January is 23:30 GMT (not night).
        var summer = RiskEngine.Assess(Input(Landlord, 640, at: new DateTimeOffset(2026, 7, 1, 23, 30, 0, TimeSpan.Zero)), Habitual(), null);
        var winter = RiskEngine.Assess(Input(Landlord, 640, at: new DateTimeOffset(2026, 1, 15, 23, 30, 0, TimeSpan.Zero)), Habitual(), null);
        Assert.True(summer.HasSignal(RiskEngine.Codes.NightTime));
        Assert.False(winter.HasSignal(RiskEngine.Codes.NightTime));
    }

    [Fact]
    public void AmountZScore_NeedsFivePayments()
    {
        var profile = new CustomerProfile(9, false);
        for (var i = 0; i < 4; i++)
        {
            profile.Record(new PaymentEvent(Noon.AddDays(-i - 1), Money.FromPounds(20), Landlord.Key), true);
        }

        Assert.Null(profile.AmountZScore(Money.FromPounds(5_000)));
        profile.Record(new PaymentEvent(Noon, Money.FromPounds(20), Landlord.Key), true);
        Assert.True(profile.AmountZScore(Money.FromPounds(5_000)) > 3);
    }

    [Fact]
    public void Score_IsCappedAt100()
    {
        var cop = new CopResult(CopOutcome.NoMatch, 0.1, "X");
        var result = RiskEngine.Assess(Input(Stranger, 50_000, cop, "SAFE ACCOUNT", newDevice: true, mule: true), Habitual(), null);
        Assert.Equal(100, result.Score);
    }
}

public class ReimbursementTests
{
    private static readonly DateTimeOffset Reported = new(2026, 11, 10, 9, 0, 0, TimeSpan.Zero); // a Tuesday

    private static ClaimedPayment Pay(decimal pounds, string psp = "Tamar Bank", int daysAgo = 3, PaymentRail rail = PaymentRail.FasterPayments, bool own = false) =>
        new(Guid.NewGuid(), Money.FromPounds(pounds), Reported.AddDays(-daysAgo), rail, psp, own);

    [Fact]
    public void Eligible_AppliesExcess_AndSplitsFiftyFifty()
    {
        var d = ReimbursementCalculator.Decide(new ClaimFacts(Reported, [Pay(2_000)], false, false, false));
        Assert.True(d.Eligible);
        Assert.Equal(Money.FromPounds(100), d.Excess);
        Assert.Equal(Money.FromPounds(1_900), d.Reimbursed);
        Assert.Equal(Money.FromPounds(950), d.SendingShare);
        Assert.Equal(Money.FromPounds(950), Assert.Single(d.ReceivingShares).Amount);
    }

    [Fact]
    public void Vulnerable_NoExcess_AndGrossNegligenceSetAside()
    {
        var d = ReimbursementCalculator.Decide(new ClaimFacts(Reported, [Pay(2_000)], Vulnerable: true, false, GrossNegligence: true));
        Assert.True(d.Eligible);
        Assert.Equal(Money.Zero, d.Excess);
        Assert.Equal(Money.FromPounds(2_000), d.Reimbursed);
    }

    [Fact]
    public void GrossNegligence_RejectsNonVulnerable() =>
        Assert.False(ReimbursementCalculator.Decide(new ClaimFacts(Reported, [Pay(2_000)], false, false, true)).Eligible);

    [Fact]
    public void CapsAt85000()
    {
        var d = ReimbursementCalculator.Decide(new ClaimFacts(Reported, [Pay(60_000), Pay(40_000, daysAgo: 2)], true, false, false));
        Assert.Equal(Money.FromPounds(85_000), d.Reimbursed);
        Assert.Equal(Money.FromPounds(100_000), d.InScope);
    }

    [Fact]
    public void ReceivingHalf_IsSharedInProportionToWhatEachBankReceived()
    {
        var d = ReimbursementCalculator.Decide(new ClaimFacts(Reported, [Pay(3_000, "A Bank"), Pay(1_000, "B Bank")], true, false, false));
        Assert.Equal(Money.FromPounds(1_500), d.ReceivingShares.Single(s => s.Psp == "A Bank").Amount);
        Assert.Equal(Money.FromPounds(500), d.ReceivingShares.Single(s => s.Psp == "B Bank").Amount);
        Assert.Equal(d.Reimbursed, d.SendingShare + d.ReceivingShares.Aggregate(Money.Zero, (s, x) => s + x.Amount));
    }

    [Fact]
    public void OutOfScopePayments_AreExcludedWithNotes()
    {
        var d = ReimbursementCalculator.Decide(new ClaimFacts(Reported,
            [Pay(500), Pay(800, rail: PaymentRail.Card), Pay(300, own: true)], true, false, false));
        Assert.Equal(Money.FromPounds(500), d.InScope);
        Assert.Equal(2, d.Notes.Count(n => n.Contains("not covered", StringComparison.Ordinal) || n.Contains("own account", StringComparison.Ordinal)));
    }

    [Fact]
    public void ReportedAfter13Months_IsRejected() =>
        Assert.False(ReimbursementCalculator.Decide(new ClaimFacts(Reported, [Pay(500, daysAgo: 400)], false, false, false)).Eligible);

    [Fact]
    public void PaymentsBeforeRulesStarted_AreNotCovered()
    {
        var old = new ClaimedPayment(Guid.NewGuid(), Money.FromPounds(500), new DateTimeOffset(2024, 9, 1, 0, 0, 0, TimeSpan.Zero), PaymentRail.FasterPayments, "X", false);
        Assert.False(ReimbursementCalculator.Decide(new ClaimFacts(new DateTimeOffset(2025, 1, 1, 0, 0, 0, TimeSpan.Zero), [old], false, false, false)).Eligible);
    }

    [Fact]
    public void FirstPartyFraud_IsRejected() =>
        Assert.False(ReimbursementCalculator.Decide(new ClaimFacts(Reported, [Pay(500)], false, FirstPartyFraud: true, false)).Eligible);

    [Theory]
    [InlineData("2026-11-10", 5, "2026-11-17")] // Tuesday + 5 business days = next Tuesday
    [InlineData("2026-11-13", 1, "2026-11-16")] // Friday + 1 = Monday
    [InlineData("2026-11-14", 1, "2026-11-16")] // Saturday + 1 = Monday
    public void AddBusinessDays_SkipsWeekends(string start, int days, string expected) =>
        Assert.Equal(DateOnly.Parse(expected, System.Globalization.CultureInfo.InvariantCulture),
            ReimbursementCalculator.AddBusinessDays(DateOnly.Parse(start, System.Globalization.CultureInfo.InvariantCulture), days));
}

public class ReviewCaseTests
{
    private static readonly DateTimeOffset Opened = new(2026, 11, 10, 9, 0, 0, TimeSpan.Zero);

    private static ReviewCase NewCase(CasePriority priority = CasePriority.Normal) => new() { PaymentId = Guid.NewGuid(), Priority = priority, OpenedAt = Opened };

    [Fact]
    public void FullFlow_ReleasesWithTwoPeople()
    {
        var c = NewCase();
        c.Assign("amara");
        c.Propose("amara", CaseAction.Release);
        c.Approve("callum", Opened.AddMinutes(30));
        Assert.Equal(CaseStatus.Released, c.Status);
        Assert.Equal("callum", c.ApprovedBy);
    }

    [Fact]
    public void ApprovingYourOwnProposal_IsRefused()
    {
        var c = NewCase();
        c.Assign("callum");
        c.Propose("callum", CaseAction.Release);
        var e = Assert.Throws<CaseRuleException>(() => c.Approve("callum", Opened));
        Assert.StartsWith("Four-eyes", e.Message, StringComparison.Ordinal);
    }

    [Fact]
    public void ProposingBeforeAssigning_IsRefused() =>
        Assert.Throws<CaseRuleException>(() => NewCase().Propose("amara", CaseAction.ConfirmFraud));

    [Fact]
    public void Reject_SendsCaseBackToAnalyst()
    {
        var c = NewCase();
        c.Assign("amara");
        c.Propose("amara", CaseAction.Release);
        c.Reject("callum");
        Assert.Equal(CaseStatus.Assigned, c.Status);
        Assert.Null(c.ProposedAction);
    }

    [Theory]
    [InlineData(CasePriority.High, 61, true)]
    [InlineData(CasePriority.High, 59, false)]
    [InlineData(CasePriority.Normal, 239, false)]
    public void Sla_DependsOnPriority(CasePriority priority, int minutes, bool overdue) =>
        Assert.Equal(overdue, NewCase(priority).IsOverdue(Opened.AddMinutes(minutes)));
}
