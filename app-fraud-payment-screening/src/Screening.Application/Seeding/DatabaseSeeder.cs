using System.Text.Json;
using Microsoft.EntityFrameworkCore;
using Screening.Application.Persistence;
using Screening.Application.Pipeline;
using Screening.Domain;

namespace Screening.Application.Seeding;

public sealed class SeedOptions
{
    public const string Section = "Seed";

    /// <summary>0 turns seeding off. Seeding only runs into an empty database.</summary>
    public int Customers { get; set; }

    public int HistoryDays { get; set; } = 30;

    public int Seed { get; set; } = 42;
}

/// <summary>Loads customers, the payee directory and a stretch of genuine history so a fresh API has profiles to score against.</summary>
public static class DatabaseSeeder
{
    public static async Task<int> SeedAsync(ScreeningDbContext db, SeedOptions options, DateTimeOffset now, CancellationToken ct)
    {
        ArgumentNullException.ThrowIfNull(db);
        ArgumentNullException.ThrowIfNull(options);
        if (options.Customers <= 0 || await db.Customers.AnyAsync(ct))
        {
            return 0;
        }

        var start = now.AddDays(-options.HistoryDays);
        var bank = SyntheticBank.Generate(options.Customers, options.HistoryDays, options.HistoryDays, options.Seed, start);
        db.Customers.AddRange(bank.Customers.Select(c => new CustomerRow
        {
            Id = c.Id,
            Name = c.Name,
            SortCode = c.Account.SortCode,
            AccountNumber = c.Account.AccountNumber,
            BirthYear = c.BirthYear,
            Vulnerable = c.Vulnerable,
        }));
        db.Directory.AddRange(bank.Directory);
        var history = bank.Payments.Where(p => !p.IsScam && p.At < now).ToList();
        db.Payments.AddRange(history.Select(p => new PaymentRow
        {
            Id = Guid.CreateVersion7(p.At),
            CustomerId = p.Request.CustomerId,
            IdempotencyKey = "seed-" + p.Request.IdempotencyKey,
            PayeeSortCode = p.Request.Payee.SortCode,
            PayeeAccountNumber = p.Request.Payee.AccountNumber,
            PayeeName = p.Request.PayeeName,
            PayeeKind = p.Request.PayeeKind,
            AmountPence = p.Request.Amount.Pence,
            Reference = p.Request.Reference,
            Channel = p.Request.Channel,
            SubmittedAt = p.At,
            Status = PaymentStatus.Released,
            CopOutcome = CopOutcome.Match,
            SignalCodes = "",
            SignalsJson = JsonSerializer.Serialize(Array.Empty<Signal>(), ScreeningProcessor.Json),
        }));
        await db.SaveChangesAsync(ct);
        return history.Count;
    }
}
