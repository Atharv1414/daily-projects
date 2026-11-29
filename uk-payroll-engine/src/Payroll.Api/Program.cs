using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Authentication;
using Microsoft.EntityFrameworkCore;
using Payroll.Api;
using Payroll.Api.Auth;
using Payroll.Api.Endpoints;
using Payroll.Application;
using Payroll.Application.Persistence;

var builder = WebApplication.CreateBuilder(args);

builder.Services.AddPayroll(builder.Configuration.GetConnectionString("Payroll") ?? "Data Source=payroll.db");
builder.Services.AddOptions<AuthOptions>().BindConfiguration(AuthOptions.Section);
builder.Services.AddAuthentication(StaffKeyHandler.SchemeName)
    .AddScheme<AuthenticationSchemeOptions, StaffKeyHandler>(StaffKeyHandler.SchemeName, null);
builder.Services.AddAuthorizationBuilder()
    .AddPolicy(Policies.Read, p => p.RequireRole("clerk", "manager", "auditor"))
    .AddPolicy(Policies.Operate, p => p.RequireRole("clerk", "manager"))
    .AddPolicy(Policies.Approve, p => p.RequireRole("manager"));
builder.Services.ConfigureHttpJsonOptions(o => o.SerializerOptions.Converters.Add(new JsonStringEnumConverter()));
builder.Services.AddProblemDetails();
builder.Services.AddExceptionHandler<ErrorHandler>();
builder.Services.AddHealthChecks().AddDbContextCheck<PayrollDbContext>();
builder.Services.AddOpenApi();

var app = builder.Build();

await using (var scope = app.Services.CreateAsyncScope())
{
    await scope.ServiceProvider.GetRequiredService<PayrollDbContext>().Database.MigrateAsync();
}

app.UseExceptionHandler();
app.UseStatusCodePages();
app.UseAuthentication();
app.UseAuthorization();
app.MapOpenApi();
app.MapHealthChecks("/health");
app.MapEmployees();
app.MapRuns();
app.MapReports();

await app.RunAsync();

/// <summary>Visible to the integration tests.</summary>
public partial class Program;
