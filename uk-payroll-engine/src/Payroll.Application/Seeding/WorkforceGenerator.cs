using System.Globalization;
using Payroll.Application.Persistence;
using Payroll.Domain;

namespace Payroll.Application.Seeding;

/// <summary>
/// A seeded, synthetic workforce for a fictional UK recruitment group. The mix is deliberately awkward:
/// Scottish and Welsh codes, K codes, emergency codes, directors, under-21s, apprentices, salary sacrifice,
/// several loan plans, opt-outs, mid-year starters and leavers. No real people or NI numbers.
/// </summary>
public static class WorkforceGenerator
{
    private static readonly string[] First = ["Amara", "Callum", "Priya", "Owen", "Siobhan", "Tomasz", "Hannah", "Kwame", "Eilidh", "Rhys", "Fatima", "George", "Niamh", "Imran", "Sophie", "Dylan"];
    private static readonly string[] Last = ["Okafor", "MacLeod", "Shah", "Jones", "Byrne", "Nowak", "Taylor", "Mensah", "Fraser", "Evans", "Hussain", "Wright", "Kelly", "Ali", "Patel", "Price"];

    public static IReadOnlyList<PensionSchemeRow> Schemes() =>
    [
        new() { Name = "Ridgeway Master Trust", Method = PensionMethod.ReliefAtSource, EmployeeRate = 0.05m, EmployerRate = 0.03m },
        new() { Name = "Ridgeway Net Pay Plan", Method = PensionMethod.NetPay, EmployeeRate = 0.05m, EmployerRate = 0.04m },
        new() { Name = "Ridgeway Smart Pension", Method = PensionMethod.SalarySacrifice, EmployeeRate = 0.06m, EmployerRate = 0.05m, QualifyingEarningsBasis = false },
    ];

    /// <summary>Employees for the given scheme ids (in the order <see cref="Schemes"/> returns them).</summary>
    public static IReadOnlyList<EmployeeRow> Employees(int count, int seed, IReadOnlyList<int> schemeIds, TaxYear year, PayFrequency? only = null)
    {
        ArgumentNullException.ThrowIfNull(schemeIds);
        var random = new Random(seed);
        var rows = new List<EmployeeRow>(count);
        for (var i = 0; i < count; i++)
        {
            var roll = random.NextDouble();
            var age = roll < 0.06 ? random.Next(17, 21) : roll < 0.97 ? random.Next(21, 66) : random.Next(66, 72);
            var apprentice = age < 25 && random.NextDouble() < 0.25;
            var director = i % 97 == 0;
            var frequency = only ?? (random.NextDouble() < 0.8 ? PayFrequency.Monthly : PayFrequency.Weekly);

            // Log-normal-ish salaries: most £22k-£45k, a long tail of senior recruiters on commission.
            var salary = Math.Round((decimal)Math.Exp(10.3 + (0.45 * Gaussian(random))), 0);
            salary = apprentice ? Math.Min(salary, 19_000m) : Math.Clamp(salary, 12_000m, 240_000m);

            var regime = random.NextDouble() switch { < 0.09 => "S", < 0.14 => "C", _ => "" };
            var codeRoll = random.NextDouble();
            var code = codeRoll switch
            {
                < 0.78 => "1257L",
                < 0.83 => "1257L M1",
                < 0.87 => "BR",
                < 0.90 => $"K{random.Next(100, 900)}",
                < 0.92 => "0T",
                < 0.94 => regime == "S" ? $"D{random.Next(0, 3)}" : "D0",
                _ => $"{random.Next(900, 1300)}L",
            };

            string[] loans = random.NextDouble() switch
            {
                < 0.20 => ["Plan2"],
                < 0.26 => ["Plan1"],
                < 0.29 => ["Plan2", "Postgraduate"],
                < 0.31 => regime == "S" ? ["Plan4"] : ["Plan5"],
                _ => [],
            };

            var start = random.NextDouble() < 0.12 ? year.FirstDay.AddDays(random.Next(20, 300)) : year.FirstDay.AddYears(-random.Next(1, 12));
            var leave = random.NextDouble() < 0.07 ? year.FirstDay.AddDays(random.Next(40, 350)) : (DateOnly?)null;
            if (leave is { } l && l <= start)
            {
                leave = null;
            }

            var dob = year.FirstDay.AddYears(-age).AddDays(-random.Next(0, 365));
            rows.Add(new EmployeeRow
            {
                PayrollNumber = $"RR{i + 1:00000}",
                FullName = $"{First[random.Next(First.Length)]} {Last[random.Next(Last.Length)]}",
                DateOfBirth = dob,
                NiNumber = SyntheticNi(i),
                TaxCode = regime + code,
                NiCategory = NiCalculator.Suggest(age, apprentice, 66),
                IsDirector = director,
                IsApprentice = apprentice,
                Frequency = frequency,
                AnnualSalary = salary,
                WeeklyHours = apprentice ? 30m : 37.5m,
                StudentLoans = string.Join(',', loans),
                PensionSchemeId = schemeIds.Count == 0 ? null : schemeIds[random.Next(schemeIds.Count)],
                PensionOptedOut = random.NextDouble() < 0.09,
                StartDate = start,
                LeaveDate = leave,
                PreviousTaxablePay = start > year.FirstDay && random.NextDouble() < 0.5 ? Math.Round(salary * (start.DayNumber - year.FirstDay.DayNumber) / 365m, 2) : 0m,
                PreviousEmploymentTaxYear = year.StartYear,
            });
            var row = rows[^1];
            row.PreviousTax = Math.Round(Math.Max(0m, row.PreviousTaxablePay - (12_570m * (start.DayNumber - year.FirstDay.DayNumber) / 365m)) * 0.2m, 2);
        }

        return rows;
    }

    /// <summary>
    /// QQ is the prefix HMRC uses in its own examples and never issues, so these validate but cannot be anyone's.
    /// </summary>
    private static string SyntheticNi(int i) =>
        string.Create(CultureInfo.InvariantCulture, $"QQ{i % 1_000_000:000000}{(char)('A' + (i / 1_000_000 % 4))}");

    private static double Gaussian(Random random)
    {
        var u1 = 1.0 - random.NextDouble();
        var u2 = random.NextDouble();
        return Math.Sqrt(-2.0 * Math.Log(u1)) * Math.Cos(2.0 * Math.PI * u2);
    }
}
