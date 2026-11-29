namespace Payroll.Domain;

/// <summary>A slice of taxable pay. <see cref="UpTo"/> is an annual figure of taxable pay; null means no ceiling.</summary>
public sealed record TaxBand(string Name, decimal Rate, decimal? UpTo);

/// <summary>Class 1 NI thresholds as published per period. Annual figures are used for directors.</summary>
public sealed record NiThresholds(decimal Lel, decimal St, decimal Pt, decimal Uel)
{
    /// <summary>The upper secondary thresholds for under-21s, apprentices and veterans equal the UEL in these years.</summary>
    public decimal Ust => Uel;
}

public sealed record StudentLoanPlan(StudentLoanType Type, decimal AnnualThreshold, decimal Rate);

public enum StudentLoanType
{
    Plan1,
    Plan2,
    Plan4,
    Plan5,
    Postgraduate,
}

/// <summary>Automatic enrolment figures for one pay frequency.</summary>
public sealed record AutoEnrolmentThresholds(decimal Trigger, decimal LowerQualifying, decimal UpperQualifying);

/// <summary>
/// Everything that changes from one tax year to the next, in one immutable object. Calculators take it as an
/// argument rather than reading statics, so a test or a back-pay recalculation can run against any year.
/// </summary>
public sealed record TaxYearRules
{
    public required TaxYear Year { get; init; }

    public required IReadOnlyDictionary<TaxRegime, IReadOnlyList<TaxBand>> Bands { get; init; }

    public required IReadOnlyDictionary<PayFrequency, NiThresholds> NiPerPeriod { get; init; }

    public required NiThresholds NiAnnual { get; init; }

    public required decimal EmployeeMainRate { get; init; }

    public required decimal EmployeeAdditionalRate { get; init; }

    public required decimal EmployeeReducedRate { get; init; }

    public required decimal EmployerRate { get; init; }

    public required IReadOnlyList<StudentLoanPlan> StudentLoans { get; init; }

    public required IReadOnlyDictionary<PayFrequency, AutoEnrolmentThresholds> AutoEnrolment { get; init; }

    public required decimal EmployeeMinimumPensionRate { get; init; }

    public required decimal EmployerMinimumPensionRate { get; init; }

    public required int StatePensionAge { get; init; }

    public required decimal EmploymentAllowance { get; init; }

    /// <summary>PAYE may never take more than this share of a period's pay (the K-code "regulatory limit").</summary>
    public decimal RegulatoryLimit { get; init; } = 0.5m;

    public IReadOnlyList<TaxBand> BandsFor(TaxRegime regime) =>
        Bands.TryGetValue(regime, out var bands) ? bands : throw new PayrollException($"No {regime} bands for {Year}.");

    public decimal BasicRate(TaxRegime regime) => BandsFor(regime).First(b => b.Name == "basic").Rate;

    public StudentLoanPlan Plan(StudentLoanType type) => StudentLoans.First(p => p.Type == type);
}

/// <summary>The catalogue of years the engine knows. Adding a year means adding one factory method here.</summary>
public static class RuleBook
{
    private static readonly Dictionary<int, TaxYearRules> Years = new() { [2025] = Year2025() };

    public static IReadOnlyCollection<TaxYear> Supported => [.. Years.Keys.Select(y => new TaxYear(y))];

    public static TaxYearRules For(TaxYear year) =>
        Years.TryGetValue(year.StartYear, out var rules)
            ? rules
            : throw new PayrollException($"Tax year {year} is not configured.");

    /// <summary>2025/26, from HMRC's "Rates and thresholds for employers 2025 to 2026" and TPR guidance.</summary>
    public static TaxYearRules Year2025()
    {
        IReadOnlyList<TaxBand> rest =
        [
            new("basic", 0.20m, 37_700m),
            new("higher", 0.40m, 125_140m),
            new("additional", 0.45m, null),
        ];
        IReadOnlyList<TaxBand> scotland =
        [
            new("starter", 0.19m, 2_827m),
            new("basic", 0.20m, 14_921m),
            new("intermediate", 0.21m, 31_092m),
            new("higher", 0.42m, 62_430m),
            new("advanced", 0.45m, 125_140m),
            new("top", 0.48m, null),
        ];

        return new TaxYearRules
        {
            Year = new TaxYear(2025),
            Bands = new Dictionary<TaxRegime, IReadOnlyList<TaxBand>>
            {
                [TaxRegime.RestOfUk] = rest,
                [TaxRegime.Wales] = rest,
                [TaxRegime.Scotland] = scotland,
            },
            NiPerPeriod = new Dictionary<PayFrequency, NiThresholds>
            {
                [PayFrequency.Weekly] = new(125m, 96m, 242m, 967m),
                [PayFrequency.Fortnightly] = new(250m, 192m, 484m, 1_934m),
                [PayFrequency.FourWeekly] = new(500m, 385m, 967m, 3_867m),
                [PayFrequency.Monthly] = new(542m, 417m, 1_048m, 4_189m),
            },
            NiAnnual = new(6_500m, 5_000m, 12_570m, 50_270m),
            EmployeeMainRate = 0.08m,
            EmployeeAdditionalRate = 0.02m,
            EmployeeReducedRate = 0.0185m,
            EmployerRate = 0.15m,
            StudentLoans =
            [
                new(StudentLoanType.Plan1, 26_065m, 0.09m),
                new(StudentLoanType.Plan2, 28_470m, 0.09m),
                new(StudentLoanType.Plan4, 32_745m, 0.09m),
                new(StudentLoanType.Plan5, 25_000m, 0.09m),
                new(StudentLoanType.Postgraduate, 21_000m, 0.06m),
            ],
            AutoEnrolment = new Dictionary<PayFrequency, AutoEnrolmentThresholds>
            {
                [PayFrequency.Weekly] = new(192m, 120m, 967m),
                [PayFrequency.Fortnightly] = new(384m, 240m, 1_934m),
                [PayFrequency.FourWeekly] = new(768m, 480m, 3_867m),
                [PayFrequency.Monthly] = new(833m, 520m, 4_189m),
            },
            EmployeeMinimumPensionRate = 0.05m,
            EmployerMinimumPensionRate = 0.03m,
            StatePensionAge = 66,
            EmploymentAllowance = 10_500m,
        };
    }
}
