using Payroll.Domain;

namespace Payroll.Tests;

internal static class Make
{
    public static readonly TaxYearRules Rules = RuleBook.Year2025();
    public static readonly TaxYear Year = new(2025);

    public static PayPeriod Month(int n) => PayPeriods.Create(Year, PayFrequency.Monthly, n);

    public static PayslipInput Input(decimal gross, string code = "1257L", int month = 1, NiCategory ni = NiCategory.A, int age = 35) => new()
    {
        EmployeeRef = "T1",
        Period = Month(month),
        TaxCode = TaxCode.Parse(code),
        NiCategory = ni,
        Age = age,
        Elements = [new PayElement(PayElementKind.Salary, "Salary", gross)],
    };

    public static PayeResult Paye(string code, decimal pay, int month = 1, decimal payToDate = 0m, decimal taxToDate = 0m) =>
        PayeCalculator.Calculate(new PayeInput(TaxCode.Parse(code), Month(month), pay, payToDate, taxToDate), Rules);
}

public sealed class TaxCodeTests
{
    [Theory]
    [InlineData("1257L", TaxRegime.RestOfUk, TaxCodeKind.Allowance, 1257, true)]
    [InlineData("s1257l", TaxRegime.Scotland, TaxCodeKind.Allowance, 1257, true)]
    [InlineData("C1257L W1", TaxRegime.Wales, TaxCodeKind.Allowance, 1257, false)]
    [InlineData("1257LM1", TaxRegime.RestOfUk, TaxCodeKind.Allowance, 1257, false)]
    [InlineData("K475", TaxRegime.RestOfUk, TaxCodeKind.Negative, 475, true)]
    [InlineData("SK1100 X", TaxRegime.Scotland, TaxCodeKind.Negative, 1100, false)]
    [InlineData("BR", TaxRegime.RestOfUk, TaxCodeKind.FlatRate, 0, true)]
    [InlineData("0T", TaxRegime.RestOfUk, TaxCodeKind.NoAllowance, 0, true)]
    [InlineData("NT", TaxRegime.RestOfUk, TaxCodeKind.NoTax, 0, true)]
    [InlineData("1100M", TaxRegime.RestOfUk, TaxCodeKind.Allowance, 1100, true)]
    public void Parse_ValidCodes(string text, TaxRegime regime, TaxCodeKind kind, int number, bool cumulative)
    {
        var code = TaxCode.Parse(text);
        Assert.Equal((regime, kind, number, cumulative), (code.Regime, code.Kind, code.Number, code.IsCumulative));
    }

    [Theory]
    [InlineData("")]
    [InlineData("1257")]
    [InlineData("L1257")]
    [InlineData("1257Q")]
    [InlineData("D2")]
    [InlineData("SD4")]
    [InlineData("1257L M2")]
    [InlineData("X1257L")]
    public void Parse_RejectsCodesHmrcWouldNotIssue(string text) => Assert.False(TaxCode.TryParse(text, out _));

    [Theory]
    [InlineData("SD0", "intermediate")]
    [InlineData("SD1", "higher")]
    [InlineData("SD3", "top")]
    [InlineData("D0", "higher")]
    [InlineData("D1", "additional")]
    [InlineData("CBR", "basic")]
    public void DCodes_MapToTheRightBandPerRegime(string text, string band) => Assert.Equal(band, TaxCode.Parse(text).FlatBand);

    [Fact]
    public void AllowanceIsCodeTimesTenPlusNine() => Assert.Equal(12_579m, TaxCode.Parse("1257L").AnnualAdjustment);
}

public sealed class PayeTests
{
    [Fact]
    public void Standard30kSalary_Month1_MatchesExactPercentageMethod()
    {
        var result = Make.Paye("1257L", 2_500m);
        Assert.Equal(1_048.25m, result.FreePayToDate);
        Assert.Equal(1_451m, result.TaxableToDate);
        Assert.Equal(290.20m, result.Tax);
    }

    [Fact]
    public void CumulativeYear_TotalsToAnnualTaxOnTaxablePay()
    {
        decimal payToDate = 0m, taxToDate = 0m;
        for (var month = 1; month <= 12; month++)
        {
            var r = Make.Paye("1257L", 2_500m, month, payToDate, taxToDate);
            payToDate += 2_500m;
            taxToDate += r.Tax;
        }

        Assert.Equal((30_000m - 12_579m) * 0.20m, taxToDate);
    }

    [Fact]
    public void Cumulative_GivesARefundWhenPayStops()
    {
        var month1 = Make.Paye("1257L", 2_500m);
        var month2 = Make.Paye("1257L", 0m, 2, 2_500m, month1.Tax);
        Assert.Equal(80.60m, month2.TaxDueToDate);
        Assert.Equal(-209.60m, month2.Tax);
    }

    [Fact]
    public void Month1Basis_IgnoresYearToDate()
    {
        var cumulative = Make.Paye("1257L", 2_500m, 6, 0m, 0m);
        var nonCumulative = Make.Paye("1257L M1", 2_500m, 6, 0m, 0m);
        Assert.Equal(290.20m, nonCumulative.Tax);
        Assert.True(cumulative.Tax < 0m || cumulative.Tax == 0m);
        Assert.False(nonCumulative.Cumulative);
    }

    [Fact]
    public void HigherRate_AppliesAboveProRatedBand()
    {
        // £6,000 in month 1: taxable 4,951; basic band for one month is ceil(37,700 / 12) = 3,142.
        var r = Make.Paye("1257L", 6_000m);
        Assert.Equal((3_142m * 0.20m) + ((4_951m - 3_142m) * 0.40m), r.Tax);
    }

    [Fact]
    public void Scottish_UsesSixBands()
    {
        var r = Make.Paye("S1257L", 6_000m);
        Assert.Contains(r.Workings, w => w.StartsWith("starter", StringComparison.Ordinal));
        Assert.Contains(r.Workings, w => w.StartsWith("intermediate", StringComparison.Ordinal));
        Assert.True(r.Tax > Make.Paye("1257L", 6_000m).Tax, "Scottish taxpayers on £72k pay more than rUK");
    }

    [Fact]
    public void KCode_AddsPayAndHitsTheRegulatoryLimit()
    {
        var normal = Make.Paye("K500", 1_000m);
        Assert.Equal(283.40m, normal.Tax);
        Assert.False(normal.RegulatoryLimitApplied);

        var big = Make.Paye("K5000", 1_000m);
        Assert.Equal(500m, big.Tax);
        Assert.True(big.RegulatoryLimitApplied);
    }

    [Theory]
    [InlineData("BR", 200.00)]
    [InlineData("D0", 400.00)]
    [InlineData("D1", 450.00)]
    [InlineData("SD2", 450.00)]
    [InlineData("NT", 0.00)]
    [InlineData("0T", 200.00)]
    public void FlatAndSpecialCodes(string code, double expected) =>
        Assert.Equal((decimal)expected, Make.Paye(code, 1_000m).Tax);

    [Fact]
    public void Week53_IsTaxedOnAWeek1Basis()
    {
        var period = PayPeriods.Create(Make.Year, PayFrequency.Weekly, 53);
        var r = PayeCalculator.Calculate(new PayeInput(TaxCode.Parse("1257L"), period, 600m, 30_000m, 3_000m), Make.Rules);
        Assert.False(r.Cumulative);
        Assert.Equal(241.91m, r.FreePayToDate);
        Assert.Equal(71.60m, r.Tax);
    }
}

public sealed class NationalInsuranceTests
{
    [Theory]
    [InlineData(NiCategory.A, 2_500, 116.16, 312.45)]
    [InlineData(NiCategory.B, 2_500, 26.86, 312.45)]
    [InlineData(NiCategory.C, 2_500, 0, 312.45)]
    [InlineData(NiCategory.M, 2_500, 116.16, 0)]
    [InlineData(NiCategory.H, 5_000, 267.50, 121.65)]
    [InlineData(NiCategory.J, 2_500, 29.04, 312.45)]
    [InlineData(NiCategory.X, 2_500, 0, 0)]
    [InlineData(NiCategory.A, 1_000, 0, 87.45)]
    [InlineData(NiCategory.A, 400, 0, 0)]
    public void MonthlyCategories(NiCategory category, double pay, double employee, double employer)
    {
        var r = NiCalculator.ForPeriod(category, (decimal)pay, PayFrequency.Monthly, Make.Rules);
        Assert.Equal(((decimal)employee, (decimal)employer), (r.Employee, r.Employer));
    }

    [Fact]
    public void AboveUel_PaysTwoPercent()
    {
        var r = NiCalculator.ForPeriod(NiCategory.A, 6_000m, PayFrequency.Monthly, Make.Rules);
        Assert.Equal(Money.RoundNi(((4_189m - 1_048m) * 0.08m) + ((6_000m - 4_189m) * 0.02m)), r.Employee);
    }

    [Fact]
    public void LelIsReportedEvenWhenNoNiIsDue()
    {
        var r = NiCalculator.ForPeriod(NiCategory.A, 600m, PayFrequency.Monthly, Make.Rules);
        Assert.Equal((0m, 600m), (r.Employee, r.EarningsAtOrAboveLel));
    }

    [Fact]
    public void Director_AnnualMethodCatchesUpOnABonus()
    {
        // An employee paid a £20k bonus in one month pays 2% on most of it; a director does not escape the 8%.
        var employee = NiCalculator.ForPeriod(NiCategory.A, 22_000m, PayFrequency.Monthly, Make.Rules);
        var director = NiCalculator.ForDirector(NiCategory.A, 22_000m, 0m, 0m, Make.Rules);
        Assert.Equal(0m, director.Employee - Money.RoundNi((22_000m - 12_570m) * 0.08m));
        Assert.True(director.Employee > employee.Employee);
    }

    [Theory]
    [InlineData(0.125, 0.12)]
    [InlineData(0.126, 0.13)]
    [InlineData(0.124, 0.12)]
    public void NiRounding_HalfPennyGoesDown(double raw, double expected) => Assert.Equal((decimal)expected, Money.RoundNi((decimal)raw));

    [Theory]
    [InlineData(15, false, NiCategory.X)]
    [InlineData(19, false, NiCategory.M)]
    [InlineData(23, true, NiCategory.H)]
    [InlineData(23, false, NiCategory.A)]
    [InlineData(67, false, NiCategory.C)]
    public void SuggestCategory(int age, bool apprentice, NiCategory expected) => Assert.Equal(expected, NiCalculator.Suggest(age, apprentice, 66));
}

public sealed class LoansAndPensionTests
{
    [Fact]
    public void Plan2_RoundsDownToWholePounds()
    {
        var r = StudentLoanCalculator.Calculate([StudentLoanType.Plan2], 2_500m, PayFrequency.Monthly, Make.Rules);
        Assert.Equal(11m, r.Total);
    }

    [Fact]
    public void TwoUndergraduatePlans_UseTheLowestThresholdOnce_PlusPostgraduate()
    {
        var r = StudentLoanCalculator.Calculate(
            [StudentLoanType.Plan2, StudentLoanType.Plan1, StudentLoanType.Postgraduate], 3_000m, PayFrequency.Monthly, Make.Rules);
        Assert.Equal(StudentLoanType.Plan1, r.PlanUsed);
        Assert.Equal(decimal.Floor((3_000m - (26_065m / 12m)) * 0.09m), r.Undergraduate);
        Assert.Equal(decimal.Floor((3_000m - 1_750m) * 0.06m), r.Postgraduate);
    }

    [Theory]
    [InlineData(35, 2_500, WorkerCategory.EligibleJobholder)]
    [InlineData(20, 2_500, WorkerCategory.NonEligibleJobholder)]
    [InlineData(35, 700, WorkerCategory.NonEligibleJobholder)]
    [InlineData(35, 500, WorkerCategory.EntitledWorker)]
    [InlineData(70, 2_500, WorkerCategory.NonEligibleJobholder)]
    [InlineData(80, 2_500, WorkerCategory.NotAssessed)]
    public void AutoEnrolmentAssessment(int age, double pay, WorkerCategory expected) =>
        Assert.Equal(expected, PensionCalculator.Assess(age, (decimal)pay, PayFrequency.Monthly, Make.Rules));

    [Fact]
    public void ReliefAtSource_DeductsEightyPercentOfQualifyingEarnings()
    {
        var scheme = new PensionScheme("Test", PensionMethod.ReliefAtSource, 0.05m, 0.03m);
        var r = PensionCalculator.Calculate(new PensionMembership(scheme, false, false), 35, 2_500m, PayFrequency.Monthly, TaxRegime.RestOfUk, Make.Rules);
        Assert.Equal(1_980m, r.PensionableEarnings);
        Assert.Equal((99m, 79.20m, 59.40m), (r.EmployeeGrossContribution, r.EmployeeDeduction, r.EmployerContribution));
    }

    [Fact]
    public void NetPay_ReducesTaxButNotNi()
    {
        var scheme = new PensionScheme("Test", PensionMethod.NetPay, 0.05m, 0.03m);
        var withPension = PayslipCalculator.Calculate(Make.Input(2_500m) with { Pension = new(scheme, false, false) }, Make.Rules);
        var without = PayslipCalculator.Calculate(Make.Input(2_500m), Make.Rules);
        Assert.Equal(without.EmployeeNi, withPension.EmployeeNi);
        Assert.True(withPension.Tax < without.Tax);
        Assert.Equal(2_401m, withPension.TaxablePay);
    }

    [Fact]
    public void SalarySacrifice_ReducesNiAndIsCappedAtMinimumWage()
    {
        var scheme = new PensionScheme("Test", PensionMethod.SalarySacrifice, 0.10m, 0.05m, QualifyingEarningsBasis: false);
        var normal = PayslipCalculator.Calculate(Make.Input(2_500m) with { Pension = new(scheme, false, false) }, Make.Rules);
        Assert.Equal(250m, normal.SalarySacrifice);
        Assert.Equal(2_250m, normal.NiableEarnings);
        Assert.Equal(375m, normal.EmployerPension);

        var capped = PayslipCalculator.Calculate(Make.Input(2_500m) with { Pension = new(scheme, false, false), MinimumWageFloor = 2_400m }, Make.Rules);
        Assert.Equal(100m, capped.SalarySacrifice);
        Assert.Equal(225m, capped.EmployerPension);
    }

    [Fact]
    public void OptedOut_GetsNoContributions()
    {
        var scheme = new PensionScheme("Test", PensionMethod.ReliefAtSource, 0.05m, 0.03m);
        var slip = PayslipCalculator.Calculate(Make.Input(2_500m) with { Pension = new(scheme, true, false) }, Make.Rules);
        Assert.Equal((0m, 0m), (slip.EmployeePension, slip.EmployerPension));
    }
}

public sealed class PayslipTests
{
    [Fact]
    public void NetPay_ReconcilesToGrossLessDeductions()
    {
        var input = Make.Input(3_200m) with
        {
            StudentLoans = [StudentLoanType.Plan2],
            Pension = new(new PensionScheme("RAS", PensionMethod.ReliefAtSource, 0.05m, 0.03m), false, false),
        };
        var s = PayslipCalculator.Calculate(input, Make.Rules);
        Assert.Equal(s.Gross - s.SalarySacrifice - s.Tax - s.EmployeeNi - s.StudentLoan - s.PostgraduateLoan - s.EmployeePension, s.NetPay);
        Assert.Equal(s.Tax, s.YearToDateAfter.Tax);
    }

    /// <summary>Property-style check over 2,000 seeded random employees: the books always balance.</summary>
    [Fact]
    public void RandomisedInvariants_HoldForEveryPayslip()
    {
        var random = new Random(7);
        string[] codes = ["1257L", "S1257L", "K300", "BR", "0T", "1257L M1", "SD1", "NT", "C1100L"];
        var categories = Enum.GetValues<NiCategory>();
        for (var i = 0; i < 2_000; i++)
        {
            var gross = Math.Round((decimal)(random.NextDouble() * 15_000), 2);
            var input = Make.Input(gross, codes[random.Next(codes.Length)], random.Next(1, 13), categories[random.Next(categories.Length)], random.Next(16, 75)) with
            {
                YearToDate = new YearToDate(TaxablePay: gross * 3, Tax: Math.Round(gross * 0.5m, 2)),
                StudentLoans = random.Next(3) == 0 ? [StudentLoanType.Plan2] : [],
            };
            var s = PayslipCalculator.Calculate(input, Make.Rules);
            Assert.Equal(s.Gross - s.SalarySacrifice - s.Tax - s.EmployeeNi - s.StudentLoan - s.PostgraduateLoan - s.EmployeePension, s.NetPay);
            Assert.True(s.EmployeeNi >= 0m && s.EmployerNi >= 0m && s.StudentLoan >= 0m);
            Assert.True(s.Tax <= Money.TruncatePence(s.TaxablePay * 0.5m) || input.TaxCode.Kind != TaxCodeKind.Negative);
            Assert.Equal(Money.TruncatePence(s.Tax), s.Tax);
        }
    }

    [Fact]
    public void NegativeGross_IsRejected() =>
        Assert.Throws<PayrollException>(() => PayslipCalculator.Calculate(Make.Input(-1m), Make.Rules));

    [Fact]
    public void WrongYearRules_AreRejected()
    {
        var input = Make.Input(1_000m) with { Period = PayPeriods.Create(new TaxYear(2024), PayFrequency.Monthly, 1) };
        Assert.Throws<PayrollException>(() => PayslipCalculator.Calculate(input, Make.Rules));
    }

    [Theory]
    [InlineData("2025-04-06", PayFrequency.Monthly, 1)]
    [InlineData("2025-05-05", PayFrequency.Monthly, 1)]
    [InlineData("2025-05-06", PayFrequency.Monthly, 2)]
    [InlineData("2026-03-31", PayFrequency.Monthly, 12)]
    [InlineData("2026-04-05", PayFrequency.Weekly, 53)]
    [InlineData("2025-04-19", PayFrequency.Fortnightly, 1)]
    [InlineData("2025-04-20", PayFrequency.Fortnightly, 2)]
    [InlineData("2025-05-03", PayFrequency.FourWeekly, 1)]
    public void PayDates_MapToTaxPeriods(string date, PayFrequency frequency, int expected) =>
        Assert.Equal(expected, PayPeriods.ForPayDate(DateOnly.Parse(date, System.Globalization.CultureInfo.InvariantCulture), frequency).Number);

    [Fact]
    public void PeriodDates_CoverTheYearWithoutGaps()
    {
        var periods = Enumerable.Range(1, 12).Select(Make.Month).ToList();
        Assert.Equal(Make.Year.FirstDay, periods[0].StartDate);
        Assert.Equal(Make.Year.LastDay, periods[^1].EndDate);
        Assert.All(periods.Zip(periods.Skip(1)), p => Assert.Equal(p.First.EndDate.AddDays(1), p.Second.StartDate));
    }

    [Theory]
    [InlineData(StarterStatement.A, TaxRegime.RestOfUk, "1257L")]
    [InlineData(StarterStatement.B, TaxRegime.Scotland, "S1257L M1")]
    [InlineData(StarterStatement.C, TaxRegime.Wales, "CBR")]
    public void StarterChecklist_PicksTheCode(StarterStatement statement, TaxRegime regime, string expected) =>
        Assert.Equal(expected, Starters.CodeFor(statement, regime).Text);
}
