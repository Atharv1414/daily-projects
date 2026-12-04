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
using Screening.Api.Auth;
using Screening.Application.Cases;
using Screening.Application.Claims;
using Screening.Application.Payments;
using Screening.Application.Persistence;
using Screening.Application.Pipeline;
using Screening.Application.Reports;
using Screening.Domain;

namespace Screening.Tests;

/// <summary>A clock the tests move by hand, fixed at midday so night-time rules never fire by accident.</summary>
public sealed class TestClock : TimeProvider
{
    public DateTimeOffset Now { get; set; } = new(2026, 11, 10, 12, 0, 0, TimeSpan.Zero);

    public override DateTimeOffset GetUtcNow() => Now;
}

/// <summary>The real API over a throwaway SQLite file, with API keys invented for the tests.</summary>
public sealed class ScreeningApp : WebApplicationFactory<Program>
{
    private readonly string _path = Path.Combine(Path.GetTempPath(), $"screening-test-{Guid.NewGuid():N}.db");

    public static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Converters = { new JsonStringEnumConverter() } };

    public TestClock Clock { get; } = new();

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);
        builder.UseSetting("ConnectionStrings:Screening", $"Data Source={_path}");
        builder.UseSetting("Seed:Customers", "0");
        foreach (var (name, role) in new[] { ("web", "channel"), ("amara", "analyst"), ("callum", "senior"), ("priya", "senior"), ("owen", "auditor") })
        {
            builder.UseSetting($"Auth:Staff:{name}:KeySha256", Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes($"{name}-key"))));
            builder.UseSetting($"Auth:Staff:{name}:Roles:0", role);
        }

        builder.UseSetting("Logging:LogLevel:Default", "None");
        builder.ConfigureServices(s => s.AddSingleton<TimeProvider>(Clock));
    }

    public HttpClient As(string name)
    {
        var client = CreateClient();
        client.DefaultRequestHeaders.Add(StaffKeyHandler.Header, $"{name}-key");
        return client;
    }

    /// <summary>Customer 1 with a month of rent payments, a known payee, a business, and an unflagged mule account.</summary>
    public async Task SeedAsync()
    {
        await using var scope = Services.CreateAsyncScope();
        var db = scope.ServiceProvider.GetRequiredService<ScreeningDbContext>();
        db.Customers.Add(new CustomerRow { Id = 1, Name = "Ava Patel", SortCode = "401276", AccountNumber = "10000001", BirthYear = 1980 });
        db.Customers.Add(new CustomerRow { Id = 2, Name = "Graham Hall", SortCode = "401276", AccountNumber = "10000002", BirthYear = 1944, Vulnerable = true });
        db.Directory.AddRange(
            new DirectoryAccountRow { SortCode = "200000", AccountNumber = "11111111", HolderName = "Jane Doe", Psp = "Tamar Bank" },
            new DirectoryAccountRow { SortCode = "210000", AccountNumber = "22222222", HolderName = "Holloway Builders Ltd", Kind = AccountKind.Business, Psp = "Severn Mutual" },
            new DirectoryAccountRow { SortCode = "220000", AccountNumber = "33333333", HolderName = "Derek Price", Psp = "Calder Digital" });
        for (var i = 0; i < 8; i++)
        {
            db.Payments.Add(new PaymentRow
            {
                Id = Guid.NewGuid(),
                CustomerId = 1,
                IdempotencyKey = $"hist-{i}",
                PayeeSortCode = "200000",
                PayeeAccountNumber = "11111111",
                PayeeName = "Jane Doe",
                AmountPence = 60_000 + (i * 1_000),
                Reference = "RENT",
                SubmittedAt = Clock.Now.AddDays(-28 + (3 * i)),
                Status = PaymentStatus.Released,
                SignalCodes = "",
                SignalsJson = "[]",
            });
        }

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

public sealed class ApiTests : IClassFixture<ScreeningApp>, IAsyncLifetime
{
    private static int _seeded;
    private readonly ScreeningApp _app;

    public ApiTests(ScreeningApp app)
    {
        _app = app;
    }

    public async Task InitializeAsync()
    {
        if (Interlocked.Exchange(ref _seeded, 1) == 0)
        {
            await _app.SeedAsync();
        }
    }

    public Task DisposeAsync() => Task.CompletedTask;

    private static SubmitPayment Rent(decimal amount = 640) =>
        new(1, "20-00-00", "11111111", "Jane Doe", AccountKind.Personal, amount, "RENT", PaymentChannel.Mobile, false);

    private static SubmitPayment SafeAccountScam(long customer = 1, string account = "33333333") =>
        new(customer, "22-00-00", account, "Ava Patel", AccountKind.Personal, 9_500, "SAFE ACCOUNT", PaymentChannel.Web, true);

    private async Task<(HttpStatusCode Status, PaymentOutcome Outcome)> Submit(SubmitPayment body, string? key = null)
    {
        using var request = new HttpRequestMessage(HttpMethod.Post, "/payments") { Content = JsonContent.Create(body, options: ScreeningApp.Json) };
        request.Headers.Add("Idempotency-Key", key ?? Guid.NewGuid().ToString("N"));
        using var client = _app.As("web");
        var response = await client.SendAsync(request);
        return (response.StatusCode, (await response.Content.ReadFromJsonAsync<PaymentOutcome>(ScreeningApp.Json))!);
    }

    private static async Task<T> Read<T>(HttpResponseMessage response) => (await response.Content.ReadFromJsonAsync<T>(ScreeningApp.Json))!;

    [Fact]
    public async Task NoKey_Is401_AndWrongRole_Is403()
    {
        using var anonymous = _app.CreateClient();
        Assert.Equal(HttpStatusCode.Unauthorized, (await anonymous.PostAsJsonAsync("/payments", Rent(), ScreeningApp.Json)).StatusCode);
        using var auditor = _app.As("owen");
        Assert.Equal(HttpStatusCode.Forbidden, (await auditor.PostAsJsonAsync("/payments", Rent(), ScreeningApp.Json)).StatusCode);
    }

    [Fact]
    public async Task UsualRent_IsReleased_AndARetryReturnsTheSamePayment()
    {
        var key = Guid.NewGuid().ToString("N");
        var (status, first) = await Submit(Rent(), key);
        Assert.Equal(HttpStatusCode.Created, status);
        Assert.Equal(PaymentStatus.Released, first.Status);
        var (retryStatus, retry) = await Submit(Rent(), key);
        Assert.Equal(HttpStatusCode.OK, retryStatus);
        Assert.Equal(first.PaymentId, retry.PaymentId);
        Assert.True(retry.Replayed);
    }

    [Fact]
    public async Task InvalidPayment_Is422WithFieldErrors()
    {
        using var client = _app.As("web");
        var body = Rent() with { SortCode = "12-34", Amount = 10.005m, Reference = "<script>" };
        using var request = new HttpRequestMessage(HttpMethod.Post, "/payments") { Content = JsonContent.Create(body, options: ScreeningApp.Json) };
        var response = await client.SendAsync(request);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        var text = await response.Content.ReadAsStringAsync();
        foreach (var field in new[] { "Idempotency-Key", "account", "amount", "reference" })
        {
            Assert.Contains(field, text, StringComparison.Ordinal);
        }
    }

    [Fact]
    public async Task CopCheck_ShowsNameOnlyForCloseMatch()
    {
        using var client = _app.As("web");
        var close = await Read<CopResponse>(await client.PostAsJsonAsync("/cop/check", new CopCheck("200000", "11111111", "J Doe", AccountKind.Personal), ScreeningApp.Json));
        Assert.Equal(CopOutcome.CloseMatch, close.Outcome);
        Assert.Equal("Jane Doe", close.NameToShow);
        var none = await Read<CopResponse>(await client.PostAsJsonAsync("/cop/check", new CopCheck("200000", "11111111", "Kwame Okafor", AccountKind.Personal), ScreeningApp.Json));
        Assert.Equal(CopOutcome.NoMatch, none.Outcome);
        Assert.Null(none.NameToShow);
    }

    [Fact]
    public async Task ScamPayment_IsBlocked_AndOpensAHighPriorityCase()
    {
        var (_, outcome) = await Submit(SafeAccountScam());
        Assert.Equal(PaymentStatus.Blocked, outcome.Status);
        Assert.NotNull(outcome.CaseId);
        using var analyst = _app.As("amara");
        var detail = await Read<CaseDetail>(await analyst.GetAsync($"/cases/{outcome.CaseId}"));
        Assert.Equal(CasePriority.High, detail.Case.Priority);
        Assert.Contains(detail.Payment.Signals, s => s.Code == RiskEngine.Codes.CopNoMatch);
    }

    [Fact]
    public async Task CaseFlow_NeedsTwoPeople_AndReleasingTrustsThePayee()
    {
        var builder = new SubmitPayment(1, "210000", "22222222", "Holloway Builders", AccountKind.Business, 7_800, "INVOICE", PaymentChannel.Web, true);
        var (_, outcome) = await Submit(builder);
        Assert.Equal(PaymentStatus.Held, outcome.Status);
        var id = outcome.CaseId!.Value;

        using var amara = _app.As("amara");
        using var callum = _app.As("callum");
        using var priya = _app.As("priya");
        var c = await Read<CaseDetail>(await amara.PostAsJsonAsync($"/cases/{id}/assign", new { version = 0 }));
        c = await Read<CaseDetail>(await amara.PostAsJsonAsync($"/cases/{id}/propose", new { version = c.Case.Version, action = "Release", note = "Called customer: genuine kitchen fit" }));
        Assert.Equal(CaseStatus.AwaitingApproval, c.Case.Status);

        Assert.Equal(HttpStatusCode.Forbidden, (await amara.PostAsJsonAsync($"/cases/{id}/approve", new { version = c.Case.Version })).StatusCode);
        Assert.Equal(HttpStatusCode.Conflict, (await callum.PostAsJsonAsync($"/cases/{id}/approve", new { version = 0 })).StatusCode);

        c = await Read<CaseDetail>(await callum.PostAsJsonAsync($"/cases/{id}/approve", new { version = c.Case.Version }));
        Assert.Equal(CaseStatus.Released, c.Case.Status);
        Assert.Equal(PaymentStatus.ReleasedAfterReview, c.Payment.Status);
        Assert.Equal(["assigned", "proposed", "approved"], c.History.Select(h => h.Action));

        // The next invoice to the same builder is no longer a "new payee".
        var (_, next) = await Submit(builder with { Amount = 1_200, NewDevice = false });
        Assert.DoesNotContain(next.Signals, s => s.Code == RiskEngine.Codes.NewPayee);
    }

    [Fact]
    public async Task SeniorCannotApproveTheirOwnProposal()
    {
        var (_, outcome) = await Submit(SafeAccountScam() with { Amount = 9_000 });
        var id = outcome.CaseId!.Value;
        using var priya = _app.As("priya");
        var c = await Read<CaseDetail>(await priya.PostAsJsonAsync($"/cases/{id}/assign", new { version = 0 }));
        c = await Read<CaseDetail>(await priya.PostAsJsonAsync($"/cases/{id}/propose", new { version = c.Case.Version, action = "Release" }));
        var response = await priya.PostAsJsonAsync($"/cases/{id}/approve", new { version = c.Case.Version });
        Assert.Equal(HttpStatusCode.Forbidden, response.StatusCode);
        Assert.Contains("Four-eyes", await response.Content.ReadAsStringAsync(), StringComparison.Ordinal);
    }

    [Fact]
    public async Task ConfirmingFraud_PutsTheAccountOnTheMuleList_ForEveryCustomer()
    {
        using (var scope = _app.Services.CreateAsyncScope())
        {
            var db = scope.ServiceProvider.GetRequiredService<ScreeningDbContext>();
            db.Directory.Add(new DirectoryAccountRow { SortCode = "230000", AccountNumber = "44444444", HolderName = "Ade Morgan", Psp = "Tamar Bank" });
            await db.SaveChangesAsync();
        }

        var (_, outcome) = await Submit(SafeAccountScam(account: "44444444") with { SortCode = "230000" });
        var id = outcome.CaseId!.Value;
        using var amara = _app.As("amara");
        using var callum = _app.As("callum");
        var c = await Read<CaseDetail>(await amara.PostAsJsonAsync($"/cases/{id}/assign", new { version = 0 }));
        c = await Read<CaseDetail>(await amara.PostAsJsonAsync($"/cases/{id}/propose", new { version = c.Case.Version, action = "ConfirmFraud" }));
        c = await Read<CaseDetail>(await callum.PostAsJsonAsync($"/cases/{id}/approve", new { version = c.Case.Version }));
        Assert.Equal(PaymentStatus.Stopped, c.Payment.Status);

        // A small, well-named payment from a different customer to the same account is now blocked outright.
        var (_, other) = await Submit(new SubmitPayment(2, "230000", "44444444", "Ade Morgan", AccountKind.Personal, 20, "", PaymentChannel.Mobile, false));
        Assert.Equal(PaymentStatus.Blocked, other.Status);
        Assert.Contains(other.Signals, s => s.Code == RiskEngine.Codes.ConfirmedMule);
    }

    [Fact]
    public async Task CaseList_FiltersAndPages()
    {
        await Submit(SafeAccountScam() with { Amount = 8_000 });
        using var owen = _app.As("owen");
        var page = await Read<PagedResult<CaseSummary>>(await owen.GetAsync("/cases?priority=High&pageSize=1"));
        Assert.Single(page.Items);
        Assert.True(page.Total >= 1);
        Assert.All(page.Items, c => Assert.Equal(CasePriority.High, c.Priority));
        Assert.Equal(HttpStatusCode.UnprocessableEntity, (await owen.GetAsync("/cases?pageSize=500")).StatusCode);
    }

    [Fact]
    public async Task Claim_ForAReleasedPayment_IsAssessed()
    {
        var (_, paid) = await Submit(Rent(700));
        using var amara = _app.As("amara");
        var response = await amara.PostAsJsonAsync("/claims", new SubmitClaim(1, [paid.PaymentId], false, false), ScreeningApp.Json);
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        var claim = await Read<ClaimView>(response);
        Assert.True(claim.Eligible);
        Assert.Equal(600m, claim.Reimbursed);
        Assert.Equal("Tamar Bank", Assert.Single(claim.ReceivingBankShares).Bank);
    }

    [Fact]
    public async Task Claim_ForABlockedPayment_IsRefused()
    {
        var (_, blocked) = await Submit(SafeAccountScam() with { Amount = 7_000 });
        using var amara = _app.As("amara");
        var response = await amara.PostAsJsonAsync("/claims", new SubmitClaim(1, [blocked.PaymentId], false, false), ScreeningApp.Json);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
    }

    [Fact]
    public async Task VulnerableCustomer_GetsHighPriority()
    {
        var (_, outcome) = await Submit(new SubmitPayment(2, "200000", "11111111", "J Doe", AccountKind.Personal, 450, "DEPOSIT", PaymentChannel.Mobile, false));
        Assert.Equal(PaymentStatus.Held, outcome.Status);
        using var owen = _app.As("owen");
        var detail = await Read<CaseDetail>(await owen.GetAsync($"/cases/{outcome.CaseId}"));
        Assert.Equal(CasePriority.High, detail.Case.Priority);
    }

    [Fact]
    public async Task ConcurrentSubmissions_AreAllScreenedExactlyOnce()
    {
        var keys = Enumerable.Range(0, 40).Select(i => $"burst-{i % 20}").ToList();
        var results = await Task.WhenAll(keys.Select(k => Submit(Rent(12), k)));
        Assert.Equal(20, results.Select(r => r.Outcome.PaymentId).Distinct().Count());
        Assert.All(results, r => Assert.True(r.Status is HttpStatusCode.Created or HttpStatusCode.OK));
    }

    [Fact]
    public async Task Summary_ReportsHeldShareAndTopSignals()
    {
        await Submit(SafeAccountScam() with { Amount = 6_500 });
        using var owen = _app.As("owen");
        var summary = await Read<Summary>(await owen.GetAsync("/reports/summary"));
        Assert.True(summary.Payments > 0);
        Assert.InRange(summary.InterventionRate, 0.0001, 1);
        Assert.Contains(summary.TopSignals, s => s.Code == RiskEngine.Codes.CopNoMatch);
    }

    [Fact]
    public async Task Health_IsPublic()
    {
        using var client = _app.CreateClient();
        Assert.Equal(HttpStatusCode.OK, (await client.GetAsync("/health")).StatusCode);
    }
}
