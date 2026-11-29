using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using Payroll.Application.Employees;
using Payroll.Application.Persistence;
using Payroll.Application.Reports;
using Payroll.Application.Runs;

namespace Payroll.Application;

public static class DependencyInjection
{
    public static IServiceCollection AddPayroll(this IServiceCollection services, string connectionString)
    {
        services.AddDbContext<PayrollDbContext>(o => o.UseSqlite(connectionString).AddInterceptors(new SqlitePragmas()));
        services.AddOptions<PayrollOptions>().BindConfiguration(PayrollOptions.Section);
        services.AddSingleton(TimeProvider.System);
        services.AddScoped<EmployeeService>();
        services.AddScoped<PayrollRunService>();
        services.AddScoped<ReportService>();
        return services;
    }
}
