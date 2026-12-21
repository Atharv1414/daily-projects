using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using Safeguarding.Cli.Simulation;
using Safeguarding.Domain;

namespace Safeguarding.Tests;

public sealed class ApiTests : IDisposable
{
    private readonly DirectoryInfo _folder = Directory.CreateTempSubdirectory("safeguard-api");
    private readonly WebApplicationFactory<global::Program> _factory;
    private readonly DayFiles _files = new SimulatedFirm(5, new UkCalendar()).Next(new DateOnly(2026, 9, 21), 0);

    public ApiTests() => _factory = new WebApplicationFactory<global::Program>().WithWebHostBuilder(
        b => b.UseSetting("Database:Path", Path.Combine(_folder.FullName, "api.db")));

    public void Dispose()
    {
        _factory.Dispose();
        SqliteConnection.ClearAllPools();
        _folder.Delete(recursive: true);
    }

    private HttpClient Client(string? key)
    {
        var client = _factory.CreateClient();
        if (key is not null)
        {
            client.DefaultRequestHeaders.Add("X-Api-Key", key);
        }
        return client;
    }

    private async Task<HttpClient> LoadDay()
    {
        var job = Client("demo-operator");
        foreach (var (path, body) in new[]
        {
            ("/files/cashbook/2026-09-21?name=c", _files.Cashbook), ("/files/ledger/2026-09-21?name=l", _files.Ledger),
            ("/files/statement", _files.Statements[0]), ("/files/statement", _files.Statements[1]),
        })
        {
            Assert.Equal(HttpStatusCode.Created, (await job.PostAsync(path, new ByteArrayContent(body))).StatusCode);
        }
        return job;
    }

    [Theory]
    [InlineData(null, HttpStatusCode.Unauthorized)]
    [InlineData("wrong", HttpStatusCode.Unauthorized)]
    [InlineData("demo-priya", HttpStatusCode.Forbidden)]
    [InlineData("demo-operator", HttpStatusCode.Conflict)]
    public async Task Only_an_operator_can_start_a_run(string? key, HttpStatusCode expected) =>
        Assert.Equal(expected, (await Client(key).PostAsync("/runs/2026-09-21", null)).StatusCode);

    [Fact]
    public async Task A_day_goes_from_files_to_report()
    {
        var job = await LoadDay();
        Assert.Equal(HttpStatusCode.OK, (await job.PostAsync("/files/statement", new ByteArrayContent(_files.Statements[0]))).StatusCode);

        var run = await (await job.PostAsync("/runs/2026-09-21", null)).Content.ReadFromJsonAsync<JsonElement>();
        Assert.Equal(
            run.GetProperty("resourcePence").GetInt64() - run.GetProperty("owedPence").GetInt64(),
            run.GetProperty("surplusPence").GetInt64());

        var analyst = Client("demo-priya");
        var page = await analyst.GetFromJsonAsync<JsonElement>("/runs/2026-09-21/breaks?kind=InTransit&pageSize=5");
        Assert.Equal(5, page.GetProperty("items").GetArrayLength());
        Assert.True(page.GetProperty("total").GetInt32() >= 30);
        Assert.Contains("# Safeguarding reconciliation, 21 September 2026",
            await analyst.GetStringAsync("/runs/2026-09-21/report"), StringComparison.Ordinal);
        Assert.Equal(1, (await analyst.GetFromJsonAsync<JsonElement>("/runs/2026-09-21/versions")).GetArrayLength());
    }

    [Theory]
    [InlineData("/runs/2026-09-21/breaks?pageSize=5000", HttpStatusCode.UnprocessableEntity)]
    [InlineData("/runs/2020-01-01", HttpStatusCode.NotFound)]
    [InlineData("/runs/someday", HttpStatusCode.BadRequest)]
    public async Task Bad_requests_get_a_useful_status(string path, HttpStatusCode expected) =>
        Assert.Equal(expected, (await Client("demo-priya").GetAsync(path)).StatusCode);

    [Fact]
    public async Task Matches_need_an_analyst_and_real_items()
    {
        await LoadDay();
        var body = new { cashIds = new[] { 1 }, bankIds = new[] { 99999 }, reason = "guess" };
        Assert.Equal(HttpStatusCode.Forbidden, (await Client("demo-operator").PostAsJsonAsync("/matches", body)).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await Client("demo-priya").PostAsJsonAsync("/matches", body)).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound,
            (await Client("demo-priya").PostAsJsonAsync("/matches/7/decision", new { approve = true })).StatusCode);
    }

    [Fact]
    public async Task The_api_describes_itself() =>
        Assert.Contains("/runs/{day}/breaks", await Client(null).GetStringAsync("/openapi/v1.json"), StringComparison.Ordinal);
}
