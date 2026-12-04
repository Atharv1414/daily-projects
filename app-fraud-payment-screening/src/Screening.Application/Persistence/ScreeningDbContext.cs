using System.Data.Common;
using Microsoft.EntityFrameworkCore;
using Microsoft.EntityFrameworkCore.Design;
using Microsoft.EntityFrameworkCore.Diagnostics;
using Microsoft.EntityFrameworkCore.Storage.ValueConversion;

namespace Screening.Application.Persistence;

public sealed class ScreeningDbContext(DbContextOptions<ScreeningDbContext> options) : DbContext(options)
{
    public DbSet<CustomerRow> Customers => Set<CustomerRow>();

    public DbSet<DirectoryAccountRow> Directory => Set<DirectoryAccountRow>();

    public DbSet<PaymentRow> Payments => Set<PaymentRow>();

    public DbSet<CaseRow> Cases => Set<CaseRow>();

    public DbSet<CaseNoteRow> CaseNotes => Set<CaseNoteRow>();

    public DbSet<ClaimRow> Claims => Set<ClaimRow>();

    protected override void ConfigureConventions(ModelConfigurationBuilder configurationBuilder)
    {
        ArgumentNullException.ThrowIfNull(configurationBuilder);

        // SQLite cannot compare DateTimeOffset text; storing UTC ticks as an integer makes ranges and ORDER BY work.
        configurationBuilder.Properties<DateTimeOffset>().HaveConversion<DateTimeOffsetToBinaryConverter>();
        configurationBuilder.Properties<Enum>().HaveConversion<string>().HaveMaxLength(24);
    }

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        ArgumentNullException.ThrowIfNull(modelBuilder);

        modelBuilder.Entity<CustomerRow>(e =>
        {
            e.Property(x => x.Name).HasMaxLength(120);
            e.Property(x => x.SortCode).HasMaxLength(6);
            e.Property(x => x.AccountNumber).HasMaxLength(8);
            e.HasIndex(x => new { x.SortCode, x.AccountNumber }).IsUnique();
        });

        modelBuilder.Entity<DirectoryAccountRow>(e =>
        {
            e.Property(x => x.SortCode).HasMaxLength(6);
            e.Property(x => x.AccountNumber).HasMaxLength(8);
            e.Property(x => x.HolderName).HasMaxLength(140);
            e.Property(x => x.Psp).HasMaxLength(60);
            e.HasIndex(x => new { x.SortCode, x.AccountNumber }).IsUnique();
            e.HasIndex(x => x.ConfirmedMule).HasFilter("ConfirmedMule = 1");
        });

        modelBuilder.Entity<PaymentRow>(e =>
        {
            e.Property(x => x.IdempotencyKey).HasMaxLength(64);
            e.Property(x => x.PayeeSortCode).HasMaxLength(6);
            e.Property(x => x.PayeeAccountNumber).HasMaxLength(8);
            e.Property(x => x.PayeeName).HasMaxLength(140);
            e.Property(x => x.Reference).HasMaxLength(18);
            e.Property(x => x.SignalCodes).HasMaxLength(400);
            e.Property(x => x.Version).IsConcurrencyToken();

            // The database backs up the pipeline's idempotency check: one payment per customer per key.
            e.HasIndex(x => new { x.CustomerId, x.IdempotencyKey }).IsUnique();
            e.HasIndex(x => new { x.Status, x.SubmittedAt });
            e.HasIndex(x => new { x.PayeeSortCode, x.PayeeAccountNumber, x.SubmittedAt });
            e.HasIndex(x => x.SubmittedAt);
            e.HasOne<CustomerRow>().WithMany().HasForeignKey(x => x.CustomerId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<CaseRow>(e =>
        {
            e.HasIndex(x => x.PaymentId).IsUnique();
            e.HasIndex(x => new { x.Status, x.DueBy });
            e.Property(x => x.AssignedTo).HasMaxLength(64);
            e.Property(x => x.ProposedBy).HasMaxLength(64);
            e.Property(x => x.ApprovedBy).HasMaxLength(64);
            e.Property(x => x.Version).IsConcurrencyToken();
            e.HasOne<PaymentRow>().WithMany().HasForeignKey(x => x.PaymentId).OnDelete(DeleteBehavior.Restrict);
        });

        modelBuilder.Entity<CaseNoteRow>(e =>
        {
            e.HasIndex(x => x.CaseId);
            e.Property(x => x.Actor).HasMaxLength(64);
            e.Property(x => x.Action).HasMaxLength(32);
            e.Property(x => x.Detail).HasMaxLength(500);
            e.HasOne<CaseRow>().WithMany().HasForeignKey(x => x.CaseId).OnDelete(DeleteBehavior.Cascade);
        });

        modelBuilder.Entity<ClaimRow>(e =>
        {
            e.HasIndex(x => x.CustomerId);
            e.Property(x => x.CreatedBy).HasMaxLength(64);
            e.HasOne<CustomerRow>().WithMany().HasForeignKey(x => x.CustomerId).OnDelete(DeleteBehavior.Restrict);
        });
    }
}

/// <summary>Lets <c>dotnet ef</c> build migrations without starting the API.</summary>
public sealed class DesignTimeFactory : IDesignTimeDbContextFactory<ScreeningDbContext>
{
    public ScreeningDbContext CreateDbContext(string[] args) =>
        new(new DbContextOptionsBuilder<ScreeningDbContext>().UseSqlite("Data Source=design.db").Options);
}

/// <summary>WAL lets API reads carry on while the screening writer commits; the busy timeout queues writers.</summary>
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
