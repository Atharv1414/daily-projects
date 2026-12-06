using System.Net;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;

namespace MobileRating.Tests;

/// <summary>Runs the real API in memory against its own temporary SQLite file.</summary>
public sealed class ApiFactory : WebApplicationFactory<Program>
{
    private readonly string _path = Path.Combine(Path.GetTempPath(), $"rating-api-{Guid.NewGuid():N}.db");

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseSetting("Rating:ConnectionString", $"Data Source={_path}");
        builder.UseSetting("Rating:Workers", "2");
        builder.ConfigureTestServices(s => s.AddSingleton<TimeProvider>(new FixedClock(TestDb.AfterOctober)));
    }

    public HttpClient As(string? key)
    {
        var client = CreateClient();
        if (key is not null)
        {
            client.DefaultRequestHeaders.Add("X-Api-Key", key);
        }

        return client;
    }

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        SqliteConnection.ClearAllPools();
        foreach (var f in new[] { _path, _path + "-wal", _path + "-shm" })
        {
            File.Delete(f);
        }
    }
}

public sealed class ApiTests : IDisposable
{
    private const string Mediation = "mediation-dev-key";
    private const string Billing = "billing-dev-key";
    private const string Care = "care-dev-key";
    private const string Msisdn = "447700900001";

    private readonly ApiFactory _factory = new();

    public void Dispose() => _factory.Dispose();

    private static object Call(string id, int seconds, string called = "07700900123", string startedAt = "2026-10-05T10:00:00Z") =>
        new { source = "msc", eventId = id, msisdn = Msisdn, type = "Voice", startedAt, quantity = seconds, calledNumber = called, country = "GB" };

    private async Task CreateSubscriberAsync(string plan = "KIT-BASIC")
    {
        var res = await _factory.As(Billing).PutAsJsonAsync($"/v1/subscribers/{Msisdn}", new { planCode = plan, joinedOn = "2025-06-01", spendCap = 20 });
        res.EnsureSuccessStatusCode();
    }

    [Theory]
    [InlineData(null, "/v1/subscribers/447700900001/balance", HttpStatusCode.Unauthorized)]
    [InlineData("not-a-key", "/v1/subscribers/447700900001/balance", HttpStatusCode.Unauthorized)]
    [InlineData(Mediation, "/v1/subscribers/447700900001/balance", HttpStatusCode.Forbidden)]
    [InlineData(Care, "/v1/subscribers/447700900001/balance", HttpStatusCode.NotFound)]
    [InlineData(null, "/v1/plans", HttpStatusCode.OK)]
    [InlineData(null, "/health", HttpStatusCode.OK)]
    public async Task Reads_AreRoleProtected(string? key, string url, HttpStatusCode expected) =>
        Assert.Equal(expected, (await _factory.As(key).GetAsync(new Uri(url, UriKind.Relative))).StatusCode);

    [Fact]
    public async Task CustomerCare_CannotIngestOrRunBills()
    {
        var care = _factory.As(Care);
        Assert.Equal(HttpStatusCode.Forbidden, (await care.PostAsJsonAsync("/v1/usage", new { events = new[] { Call("x", 1) } })).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await care.PostAsync(new Uri("/v1/billing/cycles/2026-10/close", UriKind.Relative), null)).StatusCode);
    }

    [Fact]
    public async Task IngestThenReadBalance_EndToEnd()
    {
        await CreateSubscriberAsync();
        var ingest = await _factory.As(Mediation).PostAsJsonAsync("/v1/usage", new { events = new[] { Call("c1", 600), Call("c2", 30, "999", "2026-10-05T11:00:00Z") } });
        var result = await ingest.Content.ReadFromJsonAsync<JsonElement>();
        Assert.Equal(2, result.GetProperty("accepted").GetInt32());

        var balance = await _factory.As(Care).GetFromJsonAsync<JsonElement>($"/v1/subscribers/{Msisdn}/balance?cycle=2026-10");
        Assert.Equal(240, balance.GetProperty("minutesRemaining").GetInt32());
        Assert.Equal(2, balance.GetProperty("recordsRated").GetInt32());
    }

    [Fact]
    public async Task InvalidRecords_AreReportedNotFatal_AndEmptyBatchIs422()
    {
        await CreateSubscriberAsync();
        var mediation = _factory.As(Mediation);
        var res = await mediation.PostAsJsonAsync("/v1/usage", new { events = new[] { Call("ok", 60), Call("neg", -1) } });
        var body = await res.Content.ReadFromJsonAsync<JsonElement>();
        Assert.Equal(HttpStatusCode.OK, res.StatusCode);
        Assert.Equal("neg", body.GetProperty("rejected")[0].GetProperty("eventId").GetString());

        var empty = await mediation.PostAsJsonAsync("/v1/usage", new { events = Array.Empty<object>() });
        Assert.Equal(HttpStatusCode.UnprocessableEntity, empty.StatusCode);
    }

    [Fact]
    public async Task CsvUpload_RunsThePipeline()
    {
        await CreateSubscriberAsync();
        var csv = "source,event_id,msisdn,type,started_at,quantity,called_number,country\n" +
            "msc,1,447700900001,VOICE,2026-10-02T09:00:00Z,60,07700900123,GB\n" +
            "msc,1,447700900001,VOICE,2026-10-02T09:00:00Z,60,07700900123,GB\n" +
            "msc,2,447700900001,SMS,2026-10-02T09:05:00Z,1,+33612345678,GB\n" +
            "broken row\n";
        var res = await _factory.As(Mediation).PostAsync(new Uri("/v1/usage/csv", UriKind.Relative), new StringContent(csv, Encoding.UTF8, "text/csv"));
        var body = await res.Content.ReadFromJsonAsync<JsonElement>();
        Assert.Equal(4, body.GetProperty("rows").GetInt32());
        Assert.Equal(2, body.GetProperty("accepted").GetInt32());
        Assert.Equal(1, body.GetProperty("duplicates").GetInt32());
        Assert.Equal(1, body.GetProperty("parseErrors").GetInt32());
    }

    [Fact]
    public async Task UsageHistory_IsPaged()
    {
        await CreateSubscriberAsync();
        var events = Enumerable.Range(0, 7).Select(i => Call($"c{i}", 60, startedAt: $"2026-10-0{i + 1}T10:00:00Z")).ToArray();
        await _factory.As(Mediation).PostAsJsonAsync("/v1/usage", new { events });

        var page = await _factory.As(Care).GetFromJsonAsync<JsonElement>($"/v1/subscribers/{Msisdn}/usage?cycle=2026-10&page=2&pageSize=3");
        Assert.Equal(7, page.GetProperty("total").GetInt32());
        Assert.Equal(["c3", "c4", "c5"], page.GetProperty("items").EnumerateArray().Select(e => e.GetProperty("eventId").GetString()));
        var bad = await _factory.As(Care).GetAsync(new Uri($"/v1/subscribers/{Msisdn}/usage?pageSize=1000", UriKind.Relative));
        Assert.Equal(HttpStatusCode.UnprocessableEntity, bad.StatusCode);
    }

    [Fact]
    public async Task BillRun_IssuesBills_AndRejectsOpenOrMalformedCycles()
    {
        await CreateSubscriberAsync("KIT-5GB");
        await _factory.As(Mediation).PostAsJsonAsync("/v1/usage", new { events = new[] { Call("c1", 90, "+919876543210") } });
        var billing = _factory.As(Billing);

        var open = await billing.PostAsync(new Uri("/v1/billing/cycles/2026-11/close", UriKind.Relative), null);
        var malformed = await billing.PostAsync(new Uri("/v1/billing/cycles/october/close", UriKind.Relative), null);
        var run = await billing.PostAsync(new Uri("/v1/billing/cycles/2026-10/close", UriKind.Relative), null);
        var bill = await billing.GetFromJsonAsync<JsonElement>($"/v1/subscribers/{Msisdn}/bills/2026-10");

        Assert.Equal(HttpStatusCode.Conflict, open.StatusCode);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, malformed.StatusCode);
        Assert.Equal(HttpStatusCode.OK, run.StatusCode);
        Assert.Equal(9.88m, bill.GetProperty("total").GetDecimal()); // £8 + 90 s at £1.25/min
        Assert.Equal(HttpStatusCode.NotFound, (await billing.GetAsync(new Uri("/v1/subscribers/447700900009/bills/2026-10", UriKind.Relative))).StatusCode);
    }
}
