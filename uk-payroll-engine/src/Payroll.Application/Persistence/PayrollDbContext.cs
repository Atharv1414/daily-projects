using System.Data.Common;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Design;
using Microsoft.EntityFrameworkCore.Diagnostics;

namespace Payroll.Application.Persistence;

public sealed class PayrollDbContext(DbContextOptions<PayrollDbContext> options) : DbContext(options)
{
    public DbSet<EmployeeRow> Employees => Set<EmployeeRow>();

    public DbSet<PensionSchemeRow> PensionSchemes => Set<PensionSchemeRow>();

    public DbSet<PayrollRunRow> Runs => Set<PayrollRunRow>();

    public DbSet<PayAdjustmentRow> Adjustments => Set<PayAdjustmentRow>();

    public DbSet<PayslipRow> Payslips => Set<PayslipRow>();

    public DbSet<YearToDateRow> YearToDate => Set<YearToDateRow>();

    public DbSet<AuditRow> Audit => Set<AuditRow>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        ArgumentNullException.ThrowIfNull(modelBuilder);

        modelBuilder.Entity<EmployeeRow>(e =>
        {
            e.HasIndex(x => x.PayrollNumber).IsUnique();
            e.HasIndex(x => x.NiNumber).IsUnique();
            e.HasIndex(x => new { x.Frequency, x.StartDate });
            e.Property(x => x.PayrollNumber).HasMaxLength(16);
            e.Property(x => x.FullName).HasMaxLength(120);
            e.Property(x => x.NiNumber).HasMaxLength(9);
            e.Property(x => x.TaxCode).HasMaxLength(12);
            e.Property(x => x.StudentLoans).HasMaxLength(64);
            e.Property(x => x.NiCategory).HasConversion<string>().HasMaxLength(1);
            e.Property(x => x.Frequency).HasConversion<string>().HasMaxLength(12);
            e.Property(x => x.Version).IsConcurrencyToken();
            e.HasOne(x => x.PensionScheme).WithMany().HasForeignKey(x => x.PensionSchemeId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<PensionSchemeRow>(e =>
        {
            e.Property(x => x.Name).HasMaxLength(80);
            e.Property(x => x.Method).HasConversion<string>().HasMaxLength(20);
        });

        modelBuilder.Entity<PayrollRunRow>(e =>
        {
            // One run per pay period per frequency: the database, not the service, is the last line of defence.
            e.HasIndex(x => new { x.TaxYear, x.Frequency, x.Period }).IsUnique();
            e.HasIndex(x => x.IdempotencyKey).IsUnique();
            e.Property(x => x.IdempotencyKey).HasMaxLength(64);
            e.Property(x => x.CreatedBy).HasMaxLength(64);
            e.Property(x => x.CalculatedBy).HasMaxLength(64);
            e.Property(x => x.ApprovedBy).HasMaxLength(64);
            e.Property(x => x.Frequency).HasConversion<string>().HasMaxLength(12);
            e.Property(x => x.Status).HasConversion<string>().HasMaxLength(12);
            e.Property(x => x.Version).IsConcurrencyToken();
            e.Ignore(x => x.PayPeriod);
        });

        modelBuilder.Entity<PayAdjustmentRow>(e =>
        {
            e.HasIndex(x => new { x.RunId, x.EmployeeId });
            e.Property(x => x.Description).HasMaxLength(120);
            e.Property(x => x.Kind).HasConversion<string>().HasMaxLength(12);
            e.HasOne<PayrollRunRow>().WithMany().HasForeignKey(x => x.RunId).OnDelete(DeleteBehavior.Cascade);
            e.HasOne<EmployeeRow>().WithMany().HasForeignKey(x => x.EmployeeId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<PayslipRow>(e =>
        {
            e.HasIndex(x => new { x.RunId, x.EmployeeId }).IsUnique();
            e.HasIndex(x => x.EmployeeId);
            e.Property(x => x.PayrollNumber).HasMaxLength(16);
            e.Property(x => x.TaxCode).HasMaxLength(12);
            e.Property(x => x.NiCategory).HasConversion<string>().HasMaxLength(1);
            e.Property(x => x.WorkerCategory).HasConversion<string>().HasMaxLength(24);
            e.HasOne<PayrollRunRow>().WithMany().HasForeignKey(x => x.RunId).OnDelete(DeleteBehavior.Cascade);
            e.HasOne<EmployeeRow>().WithMany().HasForeignKey(x => x.EmployeeId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<YearToDateRow>(e =>
        {
            e.HasKey(x => new { x.EmployeeId, x.TaxYear });
            e.Property(x => x.LastPeriod).IsConcurrencyToken();
            e.HasOne<EmployeeRow>().WithMany().HasForeignKey(x => x.EmployeeId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<AuditRow>(e =>
        {
            e.HasIndex(x => x.RunId);
            e.Property(x => x.Action).HasMaxLength(32);
            e.Property(x => x.Actor).HasMaxLength(64);
            e.Property(x => x.Detail).HasMaxLength(400);
        });
    }
}

/// <summary>Lets <c>dotnet ef</c> build migrations without starting the API.</summary>
public sealed class DesignTimeFactory : IDesignTimeDbContextFactory<PayrollDbContext>
{
    public PayrollDbContext CreateDbContext(string[] args) =>
        new(new DbContextOptionsBuilder<PayrollDbContext>().UseSqlite("Data Source=design.db").Options);
}

/// <summary>WAL lets readers carry on during a write; the busy timeout makes writers queue instead of failing.</summary>
public sealed class SqlitePragmas : DbConnectionInterceptor
{
    private const string Sql = "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA busy_timeout=10000; PRAGMA foreign_keys=ON;";

    public override void ConnectionOpened(DbConnection connection, ConnectionEndEventData eventData)
    {
        ArgumentNullException.ThrowIfNull(connection);
        using var command = connection.CreateCommand();
        command.CommandText = Sql;
        command.ExecuteNonQuery();
    }

    public override async Task ConnectionOpenedAsync(
        DbConnection connection, ConnectionEndEventData eventData, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(connection);
        await using var command = connection.CreateCommand();
        command.CommandText = Sql;
        await command.ExecuteNonQueryAsync(cancellationToken);
    }
}
