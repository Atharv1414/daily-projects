using System.Diagnostics;
using System.Globalization;
using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;
using Payroll.Application;
using Payroll.Application.Persistence;
using Payroll.Application.Reports;
using Payroll.Application.Runs;
using Payroll.Application.Seeding;
using Payroll.Domain;

// Usage: dotnet run -c Release --project src/Payroll.Bench -- [employees=2000] [seed=42]
var employees = args.Length > 0 ? int.Parse(args[0], CultureInfo.InvariantCulture) : 2_000;
var seed = args.Length > 1 ? int.Parse(args[1], CultureInfo.InvariantCulture) : 42;
var year = new TaxYear(2025);
var rules = RuleBook.For(year);
var inv = CultureInfo.InvariantCulture;

Console.WriteLine(string.Create(inv, $"UK payroll engine: {year}, {employees:N0} monthly employees, seed {seed}"));
Console.WriteLine();

// 1. The pure calculator on its own: how many payslips a second, one core and all cores.
var sample = WorkforceGenerator.Employees(20_000, seed, [1, 2, 3], year, PayFrequency.Monthly);
var schemes = WorkforceGenerator.Schemes().Select((s, i) => (Id: i + 1, s)).ToDictionary(x => x.Id, x => x.s);
foreach (var e in sample)
{
    e.PensionScheme = e.PensionSchemeId is { } id ? schemes[id] : null;
}

var inputs = sample.Select(e => PayrollRunService.InputFor(e, PayPeriods.Create(year, PayFrequency.Monthly, 7), new DateOnly(2025, 10, 28), [], null, rules)).ToList();
_ = inputs.Take(500).Select(i => PayslipCalculator.Calculate(i, rules)).ToList();
var sw = Stopwatch.StartNew();
for (var round = 0; round < 5; round++)
{
    foreach (var input in inputs)
    {
        _ = PayslipCalculator.Calculate(input, rules);
    }
}

var single = inputs.Count * 5 / sw.Elapsed.TotalSeconds;
sw.Restart();
for (var round = 0; round < 5; round++)
{
    _ = inputs.AsParallel().Select(i => PayslipCalculator.Calculate(i, rules)).ToList();
}

var parallel = inputs.Count * 5 / sw.Elapsed.TotalSeconds;
Console.WriteLine(string.Create(inv, $"Calculator: {single:N0} payslips/s on one core, {parallel:N0}/s across {Environment.ProcessorCount} cores"));

// 2. A whole tax year through the real services and a real SQLite file.
var path = Path.Combine(Path.GetTempPath(), $"payroll-bench-{Guid.NewGuid():N}.db");
var services = new ServiceCollection()
    .AddSingleton<IConfiguration>(new ConfigurationBuilder().Build())
    .AddLogging(b => b.SetMinimumLevel(LogLevel.Warning).AddConsole())
    .AddPayroll($"Data Source={path}")
    .BuildServiceProvider();

try
{
    await using (var scope = services.CreateAsyncScope())
    {
        var db = scope.ServiceProvider.GetRequiredService<PayrollDbContext>();
        await db.Database.MigrateAsync();
        var schemeRows = WorkforceGenerator.Schemes();
        db.PensionSchemes.AddRange(schemeRows);
        await db.SaveChangesAsync();
        db.Employees.AddRange(WorkforceGenerator.Employees(employees, seed, [.. schemeRows.Select(s => s.Id)], year, PayFrequency.Monthly));
        await db.SaveChangesAsync();
    }

    Console.WriteLine();
    Console.WriteLine("Month  Payslips      Gross £        PAYE £      Emp NI £   Employer NI £       Net £   Calc ms  Final ms");
    var yearClock = Stopwatch.StartNew();
    Guid lastRun = default;
    for (var month = 1; month <= 12; month++)
    {
        await using var scope = services.CreateAsyncScope();
        var runs = scope.ServiceProvider.GetRequiredService<PayrollRunService>();
        var period = PayPeriods.Create(year, PayFrequency.Monthly, month);
        var payDate = period.StartDate.AddDays(22);
        var run = (await runs.CreateAsync(new CreateRun(2025, PayFrequency.Monthly, month, payDate, $"bench-{month}"), "clerk.amara")).Run;

        if (month == 9)
        {
            // A September bonus for a handful of senior recruiters, to exercise higher-rate catch-up.
            for (var id = 1; id <= 40; id++)
            {
                await runs.AddAdjustmentAsync(run.Id, new NewAdjustment(id, PayElementKind.Bonus, "H1 placement bonus", 4_500m), "clerk.amara");
            }
        }

        var calc = Stopwatch.StartNew();
        var totals = await runs.CalculateAsync(run.Id, "clerk.amara");
        var calcMs = calc.Elapsed.TotalMilliseconds;
        await runs.ApproveAsync(run.Id, "manager.callum");
        var fin = Stopwatch.StartNew();
        await runs.FinaliseAsync(run.Id, "manager.callum");
        var finMs = fin.Elapsed.TotalMilliseconds;
        lastRun = run.Id;
        Console.WriteLine(string.Create(inv,
            $"{month,5}  {totals.Payslips,8}  {totals.Gross,11:N2}  {totals.Tax,12:N2}  {totals.EmployeeNi,12:N2}  {totals.EmployerNi,14:N2}  {totals.NetPay,11:N2}  {calcMs,8:N0}  {finMs,8:N0}"));
    }

    Console.WriteLine(string.Create(inv, $"Whole year: {yearClock.Elapsed.TotalSeconds:N1} s for 12 runs"));

    await using (var scope = services.CreateAsyncScope())
    {
        var reports = scope.ServiceProvider.GetRequiredService<ReportService>();
        var p32 = await reports.P32Async(2025);
        Console.WriteLine();
        Console.WriteLine("P32 employer payment record (first three months and the year)");
        foreach (var m in p32.Months.Take(3))
        {
            Console.WriteLine(string.Create(inv,
                $"  month {m.TaxMonth,2}: PAYE £{m.Paye:N2}, loans £{m.StudentLoans:N2}, NI £{m.EmployeeNi + m.EmployerNi:N2}, allowance -£{m.EmploymentAllowanceUsed:N2}, due £{m.AmountDue:N2}"));
        }

        Console.WriteLine(string.Create(inv, $"  year: due £{p32.TotalDue:N2}, Employment Allowance left £{p32.EmploymentAllowanceRemaining:N2}"));

        var db = scope.ServiceProvider.GetRequiredService<PayrollDbContext>();
        var interesting = await db.Payslips.AsNoTracking().Where(p => p.RunId == lastRun && EF.Functions.Like(p.TaxCode, "S%")).OrderBy(p => p.PayrollNumber).FirstAsync();
        var slip = await reports.PayslipAsync(lastRun, interesting.EmployeeId);
        Console.WriteLine();
        Console.WriteLine(string.Create(inv, $"Payslip {slip.PayrollNumber}, {slip.Period}, code {slip.TaxCode}, net £{slip.NetPay:N2}"));
        foreach (var line in slip.Workings ?? [])
        {
            Console.WriteLine("  " + line);
        }
    }
}
finally
{
    await services.DisposeAsync();
    SqliteConnection.ClearAllPools();
    foreach (var suffix in new[] { "", "-wal", "-shm" })
    {
        File.Delete(path + suffix);
    }
}
