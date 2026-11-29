using System.Security.Claims;
using Payroll.Api.Auth;
using Payroll.Application.Employees;
using Payroll.Application.Reports;
using Payroll.Application.Runs;
using Payroll.Domain;

namespace Payroll.Api.Endpoints;

public sealed record CreateRunBody(int TaxYear, PayFrequency Frequency, int Period, DateOnly PayDate);

public sealed record CalculateBody(string TaxCode, NiCategory NiCategory, int Age, PayFrequency Frequency, int Period, decimal Gross,
    IReadOnlyList<StudentLoanType>? StudentLoans = null, decimal TaxablePayToDate = 0m, decimal TaxPaidToDate = 0m);

public static class PayrollEndpoints
{
    public static void MapEmployees(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/v1/employees").WithTags("Employees");

        group.MapGet("/", (EmployeeService s, PayFrequency? frequency, string? search, int? offset, int? limit, CancellationToken ct) =>
            s.ListAsync(frequency, search, offset ?? 0, limit ?? 50, ct)).RequireAuthorization(Policies.Read);

        group.MapGet("/{id:int}", (int id, EmployeeService s, CancellationToken ct) => s.GetAsync(id, ct))
            .RequireAuthorization(Policies.Read);

        group.MapPost("/", async (NewEmployee body, EmployeeService s, CancellationToken ct) =>
        {
            var created = await s.CreateAsync(body, ct);
            return Results.Created($"/v1/employees/{created.Id}", created);
        }).RequireAuthorization(Policies.Operate);

        group.MapPatch("/{id:int}", (int id, EmployeeChange body, EmployeeService s, CancellationToken ct) => s.UpdateAsync(id, body, ct))
            .RequireAuthorization(Policies.Operate);
    }

    public static void MapRuns(this IEndpointRouteBuilder app)
    {
        var group = app.MapGroup("/v1/runs").WithTags("Payroll runs");

        group.MapPost("/", async (CreateRunBody body, HttpRequest request, ClaimsPrincipal user, PayrollRunService s, CancellationToken ct) =>
        {
            var key = request.Headers["Idempotency-Key"].ToString();
            var result = await s.CreateAsync(new CreateRun(body.TaxYear, body.Frequency, body.Period, body.PayDate, key), Actor(user), ct);
            return result.Created ? Results.Created($"/v1/runs/{result.Run.Id}", result.Run) : Results.Ok(result.Run);
        }).RequireAuthorization(Policies.Operate);

        group.MapGet("/{id:guid}", (Guid id, PayrollRunService s, CancellationToken ct) => s.GetAsync(id, ct))
            .RequireAuthorization(Policies.Read);

        group.MapPost("/{id:guid}/adjustments", (Guid id, NewAdjustment body, ClaimsPrincipal user, PayrollRunService s, CancellationToken ct) =>
            s.AddAdjustmentAsync(id, body, Actor(user), ct)).RequireAuthorization(Policies.Operate);

        group.MapPost("/{id:guid}/calculate", (Guid id, ClaimsPrincipal user, PayrollRunService s, CancellationToken ct) =>
            s.CalculateAsync(id, Actor(user), ct)).RequireAuthorization(Policies.Operate);

        group.MapPost("/{id:guid}/approve", (Guid id, ClaimsPrincipal user, PayrollRunService s, CancellationToken ct) =>
            s.ApproveAsync(id, Actor(user), ct)).RequireAuthorization(Policies.Approve);

        group.MapPost("/{id:guid}/finalise", (Guid id, ClaimsPrincipal user, PayrollRunService s, CancellationToken ct) =>
            s.FinaliseAsync(id, Actor(user), ct)).RequireAuthorization(Policies.Approve);

        group.MapGet("/{id:guid}/totals", (Guid id, PayrollRunService s, CancellationToken ct) => s.TotalsAsync(id, ct))
            .RequireAuthorization(Policies.Read);

        group.MapGet("/{id:guid}/audit", (Guid id, PayrollRunService s, CancellationToken ct) => s.AuditAsync(id, ct))
            .RequireAuthorization(Policies.Read);

        group.MapGet("/{id:guid}/payslips", (Guid id, int? offset, int? limit, ReportService s, CancellationToken ct) =>
            s.PayslipsAsync(id, offset ?? 0, limit ?? 100, ct)).RequireAuthorization(Policies.Read);

        group.MapGet("/{id:guid}/payslips/{employeeId:int}", (Guid id, int employeeId, ReportService s, CancellationToken ct) =>
            s.PayslipAsync(id, employeeId, ct)).RequireAuthorization(Policies.Read);

        group.MapGet("/{id:guid}/fps-preview", (Guid id, ReportService s, CancellationToken ct) => s.FpsPreviewAsync(id, ct))
            .RequireAuthorization(Policies.Read);
    }

    public static void MapReports(this IEndpointRouteBuilder app)
    {
        app.MapGet("/v1/reports/p32/{taxYear:int}", (int taxYear, ReportService s, CancellationToken ct) => s.P32Async(taxYear, ct))
            .WithTags("Reports").RequireAuthorization(Policies.Read);

        // A stateless calculator: handy for "what would my take-home be" checks and for comparing with HMRC's tools.
        app.MapPost("/v1/calculator", (CalculateBody body) =>
        {
            var year = RuleBook.Supported.Max();
            var input = new PayslipInput
            {
                EmployeeRef = "calculator",
                Period = PayPeriods.Create(year, body.Frequency, body.Period),
                TaxCode = TaxCode.Parse(body.TaxCode),
                NiCategory = body.NiCategory,
                Age = body.Age,
                Elements = [new PayElement(PayElementKind.Salary, "Gross pay", body.Gross)],
                YearToDate = new YearToDate(TaxablePay: body.TaxablePayToDate, Tax: body.TaxPaidToDate),
                StudentLoans = body.StudentLoans ?? [],
            };
            return PayslipCalculator.Calculate(input, RuleBook.For(year));
        }).WithTags("Calculator").RequireAuthorization(Policies.Read);
    }

    private static string Actor(ClaimsPrincipal user) => user.Identity?.Name ?? "unknown";
}
