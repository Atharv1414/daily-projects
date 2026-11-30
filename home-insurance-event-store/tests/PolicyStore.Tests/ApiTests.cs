using System.Net;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using PolicyStore.Api.Auth;
using PolicyStore.Api.Endpoints;

namespace PolicyStore.Tests;

public sealed class PolicyApp : WebApplicationFactory<Program>
{
    private readonly string _path = Path.Combine(Path.GetTempPath(), $"policyapi-{Guid.NewGuid():N}.db");

    public static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Converters = { new JsonStringEnumConverter() } };

    public ManualClock Clock { get; } = new(new DateTimeOffset(2026, 3, 2, 9, 0, 0, TimeSpan.Zero));

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);
        builder.UseEnvironment("Testing");
        builder.UseSetting("ConnectionStrings:Policies", $"Data Source={_path}");
        foreach (var (name, role) in new[] { ("uma", "underwriter"), ("cal", "claims"), ("ada", "auditor"), ("ops", "admin") })
        {
            builder.UseSetting($"Auth:Staff:{name}:KeySha256", Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes($"{name}-key"))));
            builder.UseSetting($"Auth:Staff:{name}:Roles:0", role);
        }

        builder.UseSetting("Logging:LogLevel:Default", "None");
        builder.ConfigureTestServices(s => s.AddSingleton<TimeProvider>(Clock));
    }

    public HttpClient As(string name)
    {
        var client = CreateClient();
        client.DefaultRequestHeaders.Add(StaffKeyHandler.Header, $"{name}-key");
        return client;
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

public sealed class ApiTests : IClassFixture<PolicyApp>
{
    private static readonly DateTimeOffset Start = new(2026, 3, 2, 9, 0, 0, TimeSpan.Zero);
    private readonly PolicyApp app;

    public ApiTests(PolicyApp fixture)
    {
        app = fixture;
        app.Clock.Now = Start;
    }

    private static object QuoteBody(decimal buildings = 325_000) => new
    {
        holderName = "Femi Okafor",
        dateOfBirth = "1984-09-30",
        email = "femi@example.co.uk",
        postcode = "m20 4wz",
        propertyType = "Terraced",
        yearBuilt = 1908,
        bedrooms = 3,
        floodRisk = "Low",
        buildingsSumInsured = buildings,
        contentsSumInsured = 45_000m,
        voluntaryExcess = 250m,
        accidentalDamage = true,
        noClaimsYears = 4,
    };

    private static async Task<T> Read<T>(HttpResponseMessage response) => (await response.Content.ReadFromJsonAsync<T>(PolicyApp.Json))!;

    private async Task<CommandResponse> QuoteAndBindAsync()
    {
        var uma = app.As("uma");
        var quote = await Read<CommandResponse>(await uma.PostAsJsonAsync("/policies/quotes", QuoteBody()));
        var bind = await uma.PostAsJsonAsync($"/policies/{quote.PolicyId}/bind", new { inception = "2026-03-02", plan = "Monthly" });
        Assert.Equal(HttpStatusCode.OK, bind.StatusCode);
        return await Read<CommandResponse>(bind);
    }

    [Fact]
    public async Task Quote_ReturnsCreatedWithEtagAndExplainedPremium()
    {
        var response = await app.As("uma").PostAsJsonAsync("/policies/quotes", QuoteBody());
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        Assert.Equal("\"1\"", response.Headers.ETag!.Tag);
        var body = await Read<CommandResponse>(response);
        Assert.Equal("M20 4WZ", body.Policy.Postcode);
        Assert.Equal("quote-issued", Assert.Single(body.Events).Type);
        Assert.True(body.Policy.AnnualPremium!.Steps.Count >= 8);
        Assert.Equal(body.Policy.AnnualPremium.Net + body.Policy.AnnualPremium.Ipt, body.Policy.AnnualPremium.Gross);
    }

    [Fact]
    public async Task FullLifecycle_ClaimSettlementAndHistory()
    {
        var bound = await QuoteAndBindAsync();
        Assert.StartsWith("HH", bound.Policy.PolicyNumber, StringComparison.Ordinal);
        app.Clock.Advance(TimeSpan.FromDays(40));
        var cal = app.As("cal");
        var claim = await Read<CommandResponse>(await cal.PostAsJsonAsync($"/policies/{bound.PolicyId}/claims",
            new { lossDate = "2026-04-01", peril = "AccidentalDamage", reserve = 1200m, description = "TV knocked over" }));
        var claimId = claim.Policy.Claims[0].ClaimId;
        var settled = await Read<CommandResponse>(await cal.PostAsJsonAsync($"/policies/{bound.PolicyId}/claims/{claimId}/settlement", new { grossLoss = 1100m }));
        Assert.Equal(750m, settled.Policy.Claims[0].Paid);

        var history = await Read<List<HistoryEntry>>(await app.As("ada").GetAsync($"/policies/{bound.PolicyId}/events"));
        Assert.Equal(["quote-issued", "policy-bound", "claim-notified", "claim-settled"], history.Select(h => h.Type));
        Assert.Equal("cal", history[^1].Actor);
    }

    [Theory]
    [InlineData(null, HttpStatusCode.Unauthorized)]
    [InlineData("ada", HttpStatusCode.Forbidden)]
    [InlineData("cal", HttpStatusCode.Forbidden)]
    public async Task Underwriting_RequiresTheUnderwriterRole(string? who, HttpStatusCode expected)
    {
        var client = who is null ? app.CreateClient() : app.As(who);
        Assert.Equal(expected, (await client.PostAsJsonAsync("/policies/quotes", QuoteBody())).StatusCode);
    }

    [Fact]
    public async Task StaleIfMatchIsAConflict()
    {
        var bound = await QuoteAndBindAsync();
        var request = new HttpRequestMessage(HttpMethod.Post, $"/policies/{bound.PolicyId}/cancellation")
        {
            Content = JsonContent.Create(new { effectiveDate = "2026-03-10", reason = "Sold" }),
        };
        request.Headers.IfMatch.Add(new System.Net.Http.Headers.EntityTagHeaderValue("\"1\""));
        var response = await app.As("uma").SendAsync(request);
        Assert.Equal(HttpStatusCode.Conflict, response.StatusCode);
        var problem = await Read<JsonElement>(response);
        Assert.Equal(2, problem.GetProperty("currentVersion").GetInt32());
    }

    [Fact]
    public async Task IdempotencyKeyMakesQuoteRetriesSafe()
    {
        var uma = app.As("uma");
        uma.DefaultRequestHeaders.Add(PolicyEndpoints.IdempotencyHeader, $"retry-{Guid.NewGuid():N}");
        var first = await uma.PostAsJsonAsync("/policies/quotes", QuoteBody());
        var second = await uma.PostAsJsonAsync("/policies/quotes", QuoteBody());
        Assert.Equal(HttpStatusCode.Created, first.StatusCode);
        Assert.Equal(HttpStatusCode.OK, second.StatusCode);
        var (a, b) = (await Read<CommandResponse>(first), await Read<CommandResponse>(second));
        Assert.Equal(a.PolicyId, b.PolicyId);
        Assert.True(b.Duplicate);
    }

    [Fact]
    public async Task RuleBreachesAndBadInputAreProblemDetails()
    {
        var uma = app.As("uma");
        var quote = await Read<CommandResponse>(await uma.PostAsJsonAsync("/policies/quotes", QuoteBody()));
        var tooFar = await uma.PostAsJsonAsync($"/policies/{quote.PolicyId}/bind", new { inception = "2027-01-01", plan = "Annual" });
        Assert.Equal(HttpStatusCode.UnprocessableEntity, tooFar.StatusCode);
        Assert.Equal("inception-too-far", (await Read<JsonElement>(tooFar)).GetProperty("code").GetString());

        var bad = await uma.PostAsJsonAsync("/policies/quotes", new { holderName = "", dateOfBirth = "1990-01-01", email = "nope", postcode = "LS6 2AB", propertyType = "Flat", yearBuilt = 2001, bedrooms = 1, floodRisk = "Low", buildingsSumInsured = 0, contentsSumInsured = -5m, voluntaryExcess = 0, accidentalDamage = false, noClaimsYears = 0 });
        Assert.Equal(HttpStatusCode.BadRequest, bad.StatusCode);
        var errors = (await Read<JsonElement>(bad)).GetProperty("errors");
        Assert.True(errors.TryGetProperty("email", out _));
        Assert.True(errors.TryGetProperty("contentsSumInsured", out _));

        Assert.Equal(HttpStatusCode.NotFound, (await app.As("ada").GetAsync($"/policies/{Guid.NewGuid()}")).StatusCode);
    }

    [Fact]
    public async Task ReadYourWrites_ListWaitsForProjections()
    {
        var bound = await QuoteAndBindAsync();
        var position = bound.Position;
        var response = await app.As("ada").GetAsync($"/policies?q={bound.Policy.PolicyNumber}&minPosition={position}");
        Assert.False(response.Headers.Contains(PolicyEndpoints.StaleHeader));
        var page = await Read<JsonElement>(response);
        var item = Assert.Single(page.GetProperty("items").EnumerateArray());
        Assert.Equal("Live", item.GetProperty("status").GetString());
    }

    [Fact]
    public async Task CoverOnDate_AndAsAtQueries()
    {
        var bound = await QuoteAndBindAsync();
        var known = app.Clock.Now;
        app.Clock.Advance(TimeSpan.FromDays(10));
        var uma = app.As("uma");
        var adjust = await uma.PostAsJsonAsync($"/policies/{bound.PolicyId}/adjustments",
            new { effectiveDate = app.Clock.Now.ToString("yyyy-MM-dd", System.Globalization.CultureInfo.InvariantCulture), buildingsSumInsured = 400_000m, contentsSumInsured = 45_000m, voluntaryExcess = 250m, accidentalDamage = true, reason = "Extension" });
        Assert.Equal(HttpStatusCode.OK, adjust.StatusCode);

        var ada = app.As("ada");
        var early = await Read<SegmentView>(await ada.GetAsync($"/policies/{bound.PolicyId}/cover?on=2026-03-05"));
        var late = await Read<SegmentView>(await ada.GetAsync($"/policies/{bound.PolicyId}/cover?on=2026-06-01"));
        Assert.Equal(325_000m, early.Cover.BuildingsSumInsured);
        Assert.Equal(400_000m, late.Cover.BuildingsSumInsured);
        Assert.Equal(HttpStatusCode.NotFound, (await ada.GetAsync($"/policies/{bound.PolicyId}/cover?on=2028-01-01")).StatusCode);

        var asAt = await Read<PolicyView>(await ada.GetAsync($"/policies/{bound.PolicyId}?asAt={Uri.EscapeDataString(known.ToString("O", System.Globalization.CultureInfo.InvariantCulture))}"));
        Assert.Equal(325_000m, asAt.Cover!.BuildingsSumInsured);
        Assert.Equal(2, asAt.Version);
    }

    [Fact]
    public async Task AdminCanSeeAndRebuildProjections()
    {
        await QuoteAndBindAsync();
        var ops = app.As("ops");
        var rebuilt = await ops.PostAsync("/admin/projections/policy-summary/rebuild", null);
        Assert.Equal(HttpStatusCode.OK, rebuilt.StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await ops.PostAsync("/admin/projections/unknown/rebuild", null)).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await app.As("uma").GetAsync("/admin/projections")).StatusCode);
    }
}
