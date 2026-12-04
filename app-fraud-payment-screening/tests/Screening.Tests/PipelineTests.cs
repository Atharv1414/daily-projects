using Microsoft.Data.Sqlite;
using Microsoft.EntityFrameworkCore;
using Screening.Application;
using Screening.Application.Persistence;
using Screening.Application.Pipeline;
using Screening.Application.Seeding;
using Screening.Domain;

namespace Screening.Tests;

/// <summary>The batch processor against a real (in-memory) SQLite database.</summary>
public sealed class PipelineTests : IDisposable
{
    private static readonly DateTimeOffset Now = new(2026, 11, 10, 12, 0, 0, TimeSpan.Zero);
    private readonly SqliteConnection _connection = new("Data Source=:memory:");
    private readonly DbContextOptions<ScreeningDbContext> _options;

    public PipelineTests()
    {
        _connection.Open();
        _options = new DbContextOptionsBuilder<ScreeningDbContext>().UseSqlite(_connection).Options;
        using var db = new ScreeningDbContext(_options);
        db.Database.Migrate();
        db.Customers.Add(new CustomerRow { Id = 1, Name = "Ava Patel", SortCode = "401276", AccountNumber = "10000001", BirthYear = 1980 });
        db.Directory.Add(new DirectoryAccountRow { SortCode = "200000", AccountNumber = "11111111", HolderName = "Jane Doe", Psp = "Tamar Bank" });
        db.SaveChanges();
    }

    private static ScreenWork Work(string key, decimal pounds = 25, string account = "11111111") =>
        new(new PaymentRequest(1, key, new AccountRef("200000", account), "Jane Doe", AccountKind.Personal, Money.FromPounds(pounds), "DINNER", PaymentChannel.Mobile, false),
            Now, new TaskCompletionSource<PaymentOutcome>());

    private async Task<IReadOnlyList<BatchResult>> Run(params WorkItem[] items)
    {
        await using var db = new ScreeningDbContext(_options);
        return await new ScreeningProcessor(new ProfileStore(), RiskThresholds.Default).ProcessAsync(db, items, CancellationToken.None);
    }

    [Fact]
    public async Task SameKeyTwiceInOneBatch_StoresOnePayment()
    {
        var results = await Run(Work("a"), Work("a"));
        Assert.Equal(2, results.Count);
        Assert.Equal(results[0].Outcome!.PaymentId, results[1].Outcome!.PaymentId);
        Assert.True(results[1].Outcome!.Replayed);
        await using var db = new ScreeningDbContext(_options);
        Assert.Equal(1, await db.Payments.CountAsync());
    }

    [Fact]
    public async Task SameKeyInALaterBatch_ReplaysTheStoredOutcome()
    {
        var first = (await Run(Work("b"))).Single().Outcome!;
        var second = (await Run(Work("b"))).Single().Outcome!;
        Assert.Equal(first.PaymentId, second.PaymentId);
        Assert.True(second.Replayed);
    }

    [Fact]
    public async Task ReusedKeyForADifferentPayment_IsAConflict()
    {
        await Run(Work("c", 25));
        var result = (await Run(Work("c", 9_999))).Single();
        Assert.IsType<ConflictException>(result.Error);
    }

    [Fact]
    public async Task UnknownCustomer_FailsOnlyThatItem()
    {
        var stranger = new ScreenWork(Work("d").Request with { CustomerId = 999 }, Now, new TaskCompletionSource<PaymentOutcome>());
        var results = await Run(stranger, Work("e"));
        Assert.IsType<NotFoundException>(results.Single(r => r.Work == stranger).Error);
        Assert.NotNull(results.Single(r => r.Work != stranger).Outcome);
    }

    [Fact]
    public async Task HeldPayment_OpensACaseInTheSameTransaction()
    {
        var outcome = (await Run(Work("f", 12_000, account: "99999999"))).Single().Outcome!;
        Assert.NotEqual(PaymentStatus.Released, outcome.Status);
        Assert.Equal(CopOutcome.AccountNotFound, outcome.Cop);
        await using var db = new ScreeningDbContext(_options);
        var row = await db.Cases.SingleAsync();
        Assert.Equal(outcome.CaseId, row.Id);
        Assert.Equal(outcome.PaymentId, row.PaymentId);
    }

    [Fact]
    public async Task WarmAsync_RebuildsProfilesFromStoredPayments()
    {
        await Run(Work("g"), Work("h"));
        var store = new ProfileStore();
        await using var db = new ScreeningDbContext(_options);
        await store.WarmAsync(db, Now.AddMinutes(1), TimeSpan.FromDays(90), CancellationToken.None);
        Assert.True(store.Warm);
        Assert.Equal(2, store.Customer(1)!.PaymentCount);
        Assert.True(store.Customer(1)!.Payee(new AccountRef("200000", "11111111").Key)!.Trusted);
    }

    [Fact]
    public async Task Seeder_LoadsGenuineHistoryOnce()
    {
        await using var db = new ScreeningDbContext(_options);
        db.Payments.RemoveRange(db.Payments);
        db.Customers.RemoveRange(db.Customers);
        await db.SaveChangesAsync();
        var options = new SeedOptions { Customers = 50, HistoryDays = 20 };
        var loaded = await DatabaseSeeder.SeedAsync(db, options, Now, CancellationToken.None);
        Assert.True(loaded > 100);
        Assert.Equal(50, await db.Customers.CountAsync());
        Assert.Equal(0, await DatabaseSeeder.SeedAsync(db, options, Now, CancellationToken.None));
        Assert.All(await db.Payments.ToListAsync(), p => Assert.True(p.SubmittedAt < Now));
    }

    public void Dispose() => _connection.Dispose();
}

public class EvaluationTests
{
    [Fact]
    public void Generator_IsDeterministicForASeed()
    {
        var a = SyntheticBank.Generate(200, 40, 20, seed: 7);
        var b = SyntheticBank.Generate(200, 40, 20, seed: 7);
        Assert.Equal(a.Payments.Count, b.Payments.Count);
        Assert.Equal(a.Payments.Sum(p => p.Request.Amount.Pence), b.Payments.Sum(p => p.Request.Amount.Pence));
        Assert.True(a.Payments.Zip(a.Payments.Skip(1)).All(x => x.First.At <= x.Second.At));
    }

    [Fact]
    public void Rules_CatchMoreScamValueThanTheNaiveBaseline_AtALowHoldRate()
    {
        var bank = SyntheticBank.Generate(1_500, 75, 30, seed: 11);
        var from = bank.Start.AddDays(30);
        var rules = Evaluator.Run(bank, RiskThresholds.Default, from);
        var baseline = Evaluator.NaiveBaseline(bank, from);
        Assert.True(rules.Scams > 20);
        Assert.True(rules.ValueRecall > baseline.ValueRecall);
        Assert.True(rules.Recall > baseline.Recall);
        Assert.True(rules.InterventionRate < 0.03, $"hold rate {rules.InterventionRate}");
    }
}
