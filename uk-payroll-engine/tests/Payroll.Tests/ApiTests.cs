using System.Net;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using Payroll.Api.Auth;
using Payroll.Application.Employees;
using Payroll.Application.Persistence;
using Payroll.Application.Reports;
using Payroll.Application.Runs;
using Payroll.Application.Seeding;
using Payroll.Domain;

namespace Payroll.Tests;

/// <summary>The real API over a throwaway SQLite file, with three staff keys invented for the tests.</summary>
public sealed class PayrollApp : WebApplicationFactory<Program>
{
    private readonly string _path = Path.Combine(Path.GetTempPath(), $"payroll-test-{Guid.NewGuid():N}.db");

    public static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Converters = { new JsonStringEnumConverter() } };

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);
        builder.UseSetting("ConnectionStrings:Payroll", $"Data Source={_path}");
        foreach (var (name, role) in new[] { ("amara", "clerk"), ("callum", "manager"), ("priya", "manager"), ("owen", "auditor") })
        {
            builder.UseSetting($"Auth:Staff:{name}:KeySha256", Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes($"{name}-key"))));
            builder.UseSetting($"Auth:Staff:{name}:Roles:0", role);
        }

        builder.UseSetting("Logging:LogLevel:Default", "None");
    }

    public HttpClient As(string name)
    {
        var client = CreateClient();
        client.DefaultRequestHeaders.Add(StaffKeyHandler.Header, $"{name}-key");
        return client;
    }

    public async Task SeedAsync(int employees)
    {
        await using var scope = Services.CreateAsyncScope();
        var db = scope.ServiceProvider.GetRequiredService<PayrollDbContext>();
        var schemes = WorkforceGenerator.Schemes();
        db.PensionSchemes.AddRange(schemes);
        await db.SaveChangesAsync();
        db.Employees.AddRange(WorkforceGenerator.Employees(employees, 11, [.. schemes.Select(s => s.Id)], new TaxYear(2025), PayFrequency.Monthly));
        await db.SaveChangesAsync();
    }

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        SqliteConnection.ClearAllPools();
        foreach (var suffix in new[] { "", "-wal", "-shm" })
        {
            File.Delete(_path + suffix);
        }
    }
}

public sealed class ApiTests : IClassFixture<PayrollApp>
{
    private readonly PayrollApp _app;

    public ApiTests(PayrollApp app)
    {
        _app = app;
    }

    private static async Task<T> Read<T>(HttpResponseMessage response) =>
        (await response.Content.ReadFromJsonAsync<T>(PayrollApp.Json))!;

    private static async Task<HttpResponseMessage> CreateRunAsync(HttpClient client, int period, string key, int year = 2025)
    {
        using var request = new HttpRequestMessage(HttpMethod.Post, "/v1/runs");
        request.Headers.Add("Idempotency-Key", key);
        var start = PayPeriods.Create(new TaxYear(year), PayFrequency.Weekly, period).StartDate;
        request.Content = JsonContent.Create(new { taxYear = year, frequency = "Weekly", period, payDate = start.AddDays(2) }, options: PayrollApp.Json);
        return await client.SendAsync(request);
    }

    private static object Employee(string number, string ni, string? code = "1257L") => new
    {
        payrollNumber = number,
        fullName = "Test Person",
        dateOfBirth = "1990-02-14",
        niNumber = ni,
        frequency = "Weekly",
        annualSalary = 31_200m,
        weeklyHours = 37.5m,
        startDate = "2024-01-08",
        taxCode = code,
        studentLoans = new[] { "Plan2" },
    };

    [Fact]
    public async Task NoKey_Is401_AuditorCannotWrite_Is403()
    {
        Assert.Equal(HttpStatusCode.Unauthorized, (await _app.CreateClient().GetAsync(new Uri("/v1/employees", UriKind.Relative))).StatusCode);
        var response = await _app.As("owen").PostAsJsonAsync("/v1/employees", Employee("AUD-1", "QQ900001A"), PayrollApp.Json);
        Assert.Equal(HttpStatusCode.Forbidden, response.StatusCode);
    }

    [Fact]
    public async Task CreateEmployee_ValidatesAndMasksNiNumber()
    {
        var clerk = _app.As("amara");
        var bad = await clerk.PostAsJsonAsync("/v1/employees", Employee("BAD-1", "DA123456Z", "1257Q"), PayrollApp.Json);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, bad.StatusCode);
        var body = await bad.Content.ReadAsStringAsync();
        Assert.Contains("niNumber", body, StringComparison.OrdinalIgnoreCase);
        Assert.Contains("taxCode", body, StringComparison.OrdinalIgnoreCase);

        var ok = await clerk.PostAsJsonAsync("/v1/employees", Employee("EMP-1", "qq 12 34 56 a"), PayrollApp.Json);
        Assert.Equal(HttpStatusCode.Created, ok.StatusCode);
        var view = await Read<EmployeeView>(ok);
        Assert.Equal("QQ****56A", view.NiNumberMasked);
        Assert.Equal(NiCategory.A, view.NiCategory);

        var duplicate = await clerk.PostAsJsonAsync("/v1/employees", Employee("EMP-1", "QQ123457A"), PayrollApp.Json);
        Assert.Equal(HttpStatusCode.Conflict, duplicate.StatusCode);
    }

    [Fact]
    public async Task UpdateEmployee_RejectsStaleVersion()
    {
        var clerk = _app.As("amara");
        var created = await Read<EmployeeView>(await clerk.PostAsJsonAsync("/v1/employees", Employee("EMP-V", "QQ555555B"), PayrollApp.Json));
        var first = await clerk.PatchAsJsonAsync($"/v1/employees/{created.Id}", new { expectedVersion = 0, taxCode = "K120" }, PayrollApp.Json);
        Assert.Equal(HttpStatusCode.OK, first.StatusCode);
        Assert.Equal("K120", (await Read<EmployeeView>(first)).TaxCode);
        var stale = await clerk.PatchAsJsonAsync($"/v1/employees/{created.Id}", new { expectedVersion = 0, annualSalary = 1m }, PayrollApp.Json);
        Assert.Equal(HttpStatusCode.Conflict, stale.StatusCode);
    }

    [Fact]
    public async Task StarterWithoutP45_GetsEmergencyCode()
    {
        var body = new
        {
            payrollNumber = "EMP-S",
            fullName = "New Starter",
            dateOfBirth = "2001-07-01",
            niNumber = "QQ777777C",
            frequency = "Weekly",
            annualSalary = 24_000m,
            weeklyHours = 37.5m,
            startDate = "2025-06-02",
            regime = "Scotland",
            starter = "B",
        };
        var view = await Read<EmployeeView>(await _app.As("amara").PostAsJsonAsync("/v1/employees", body, PayrollApp.Json));
        Assert.Equal("S1257L M1", view.TaxCode);
    }

    [Fact]
    public async Task CreateRun_IsIdempotent_AndOnePerPeriod()
    {
        var clerk = _app.As("amara");
        var first = await CreateRunAsync(clerk, 40, "idem-a");
        Assert.Equal(HttpStatusCode.Created, first.StatusCode);
        var replay = await CreateRunAsync(clerk, 40, "idem-a");
        Assert.Equal(HttpStatusCode.OK, replay.StatusCode);
        Assert.Equal((await Read<RunView>(first)).Id, (await Read<RunView>(replay)).Id);

        Assert.Equal(HttpStatusCode.Conflict, (await CreateRunAsync(clerk, 40, "idem-b")).StatusCode);
        Assert.Equal(HttpStatusCode.Conflict, (await CreateRunAsync(clerk, 41, "idem-a")).StatusCode);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, (await CreateRunAsync(clerk, 1, "idem-c", year: 2031)).StatusCode);
    }

    [Fact]
    public async Task ConcurrentCreates_WithOneKey_MakeOneRun()
    {
        var clerk = _app.As("amara");
        var responses = await Task.WhenAll(Enumerable.Range(0, 8).Select(_ => CreateRunAsync(clerk, 45, "race-key")));
        Assert.All(responses, r => Assert.True(r.IsSuccessStatusCode, r.StatusCode.ToString()));
        var ids = await Task.WhenAll(responses.Select(Read<RunView>));
        Assert.Single(ids.Select(r => r.Id).Distinct());
    }

    [Fact]
    public async Task Calculator_EndpointReturnsWorkings()
    {
        var response = await _app.As("owen").PostAsJsonAsync(
            "/v1/calculator", new { taxCode = "1257L", niCategory = "A", age = 30, frequency = "Monthly", period = 1, gross = 2_500m }, PayrollApp.Json);
        var slip = await Read<JsonElement>(response);
        Assert.Equal(290.20m, slip.GetProperty("tax").GetDecimal());
        Assert.Equal(116.16m, slip.GetProperty("employeeNi").GetDecimal());
        Assert.True(slip.GetProperty("workings").GetArrayLength() > 4);
    }
}

/// <summary>A full lifecycle on its own database, so the year-to-date checks are not disturbed by other tests.</summary>
public sealed class LifecycleTests : IDisposable
{
    private readonly PayrollApp _app = new();

    public void Dispose() => _app.Dispose();

    private async Task<T> WithAsync<T>(Func<PayrollRunService, Task<T>> action)
    {
        await using var scope = _app.Services.CreateAsyncScope();
        return await action(scope.ServiceProvider.GetRequiredService<PayrollRunService>());
    }

    private async Task<Guid> RunMonthAsync(int month, bool finalise = true)
    {
        var start = PayPeriods.Create(new TaxYear(2025), PayFrequency.Monthly, month).StartDate;
        var run = await WithAsync(s => s.CreateAsync(new CreateRun(2025, PayFrequency.Monthly, month, start.AddDays(20), $"m{month}"), "amara"));
        await WithAsync(s => s.CalculateAsync(run.Run.Id, "amara"));
        if (finalise)
        {
            await WithAsync(s => s.ApproveAsync(run.Run.Id, "callum"));
            await WithAsync(s => s.FinaliseAsync(run.Run.Id, "callum"));
        }

        return run.Run.Id;
    }

    [Fact]
    public async Task FullLifecycle_FourEyes_SequentialPeriods_IdempotentFinalise()
    {
        _ = _app.CreateClient();
        await _app.SeedAsync(150);
        var month1 = await RunMonthAsync(1, finalise: false);

        // The calculator cannot approve their own run, over the API or directly.
        await Assert.ThrowsAsync<Payroll.Application.ControlViolationException>(() => WithAsync(s => s.ApproveAsync(month1, "amara")));
        var month2Early = await WithAsync(s => s.CreateAsync(new CreateRun(2025, PayFrequency.Monthly, 2, new DateOnly(2025, 5, 28), "m2-early"), "amara"));
        await Assert.ThrowsAsync<Payroll.Application.ConflictException>(() => WithAsync(s => s.CalculateAsync(month2Early.Run.Id, "amara")));

        await WithAsync(s => s.ApproveAsync(month1, "callum"));
        await Assert.ThrowsAsync<Payroll.Application.ConflictException>(
            () => WithAsync(s => s.AddAdjustmentAsync(month1, new NewAdjustment(1, PayElementKind.Bonus, "late", 100m), "amara")));
        var finalised = await WithAsync(s => s.FinaliseAsync(month1, "callum"));
        var again = await WithAsync(s => s.FinaliseAsync(month1, "priya"));
        Assert.Equal(RunStatus.Finalised, again.Status);
        Assert.Equal(finalised.Version, again.Version);

        var totals1 = await WithAsync(s => s.TotalsAsync(month1));
        await using var scope = _app.Services.CreateAsyncScope();
        var db = scope.ServiceProvider.GetRequiredService<PayrollDbContext>();
        var ytdTax = db.YearToDate.AsEnumerable().Sum(y => y.Tax);
        Assert.Equal(totals1.Tax, ytdTax);

        var audit = await WithAsync(s => s.AuditAsync(month1));
        Assert.Equal(["created", "calculated", "approved", "finalised"], audit.Select(a => a.Action));
    }

    [Fact]
    public async Task YearToDate_CarriesIntoTheNextPeriod_AndRecalculationReplacesPayslips()
    {
        _ = _app.CreateClient();
        await _app.SeedAsync(60);
        await RunMonthAsync(1);
        var month2 = await RunMonthAsync(2, finalise: false);
        await WithAsync(s => s.AddAdjustmentAsync(month2, new NewAdjustment(2, PayElementKind.Bonus, "Placement bonus", 3_000m), "amara"));
        Assert.Equal(RunStatus.Draft, (await WithAsync(s => s.GetAsync(month2))).Status);
        var totals = await WithAsync(s => s.CalculateAsync(month2, "amara"));
        Assert.Equal(totals.Payslips, (await WithAsync(s => s.TotalsAsync(month2))).Payslips);

        await using var scope = _app.Services.CreateAsyncScope();
        var reports = scope.ServiceProvider.GetRequiredService<ReportService>();
        var fps = await reports.FpsPreviewAsync(month2);
        var db = scope.ServiceProvider.GetRequiredService<PayrollDbContext>();
        var ytd = db.YearToDate.Single(y => y.EmployeeId == 2);
        var line = fps.Single(l => l.PayrollNumber == "RR00002");
        Assert.Equal(ytd.Tax + line.TaxThisPeriod, line.TaxToDate);
        var slip = await reports.PayslipAsync(month2, 2);
        Assert.Contains(slip.Workings!, w => w.Contains("cumulative basis, period 2", StringComparison.Ordinal) || w.Contains("non-cumulative", StringComparison.Ordinal));
    }

    [Fact]
    public async Task P32_AppliesEmploymentAllowanceUntilUsed()
    {
        _ = _app.CreateClient();
        await _app.SeedAsync(40);
        for (var m = 1; m <= 3; m++)
        {
            await RunMonthAsync(m);
        }

        await using var scope = _app.Services.CreateAsyncScope();
        var p32 = await scope.ServiceProvider.GetRequiredService<ReportService>().P32Async(2025);
        Assert.Equal(3, p32.Months.Count);
        var used = p32.Months.Sum(m => m.EmploymentAllowanceUsed);
        Assert.Equal(Math.Min(10_500m, p32.Months.Sum(m => m.EmployerNi)), used);
        Assert.Equal(10_500m - used, p32.EmploymentAllowanceRemaining);
        Assert.All(p32.Months, m => Assert.Equal(m.Paye + m.StudentLoans + m.EmployeeNi + m.EmployerNi - m.EmploymentAllowanceUsed, m.AmountDue));
    }

    [Fact]
    public void Leaver_PaidAfterLeaving_Uses0TMonth1()
    {
        var employee = new EmployeeRow
        {
            PayrollNumber = "L1",
            FullName = "Left",
            NiNumber = "QQ000001A",
            TaxCode = "S1257L",
            DateOfBirth = new DateOnly(1980, 1, 1),
            Frequency = PayFrequency.Monthly,
            AnnualSalary = 36_000m,
            StartDate = new DateOnly(2020, 1, 1),
            LeaveDate = new DateOnly(2025, 6, 30),
        };
        var input = PayrollRunService.InputFor(
            employee, Make.Month(5), new DateOnly(2025, 8, 28),
            [new PayAdjustmentRow { Kind = PayElementKind.Bonus, Description = "Late commission", Amount = 800m }], null, Make.Rules);
        Assert.Equal("S0T M1", input.TaxCode.Text);
        Assert.Equal(800m, input.Elements.Sum(e => e.Amount));
    }

    [Fact]
    public void Starter_MidPeriod_IsProRatedByCalendarDays()
    {
        var employee = new EmployeeRow
        {
            PayrollNumber = "S1",
            FullName = "Start",
            NiNumber = "QQ000002A",
            TaxCode = "1257L",
            DateOfBirth = new DateOnly(1995, 1, 1),
            Frequency = PayFrequency.Monthly,
            AnnualSalary = 36_000m,
            StartDate = new DateOnly(2025, 4, 21),
        };
        var input = PayrollRunService.InputFor(employee, Make.Month(1), new DateOnly(2025, 4, 28), [], null, Make.Rules);
        Assert.Equal(Money.RoundPence(3_000m * 15 / 30), input.Elements.Single().Amount);
    }
}
