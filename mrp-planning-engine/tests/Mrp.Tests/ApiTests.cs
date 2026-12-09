using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;
using Mrp.Application.Persistence;

namespace Mrp.Tests;

public class ApiTests : IClassFixture<ApiTests.Fixture>
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Converters = { new JsonStringEnumConverter() } };
    private readonly ApiFactory _api;

    public ApiTests(Fixture fixture)
    {
        ArgumentNullException.ThrowIfNull(fixture);
        _api = fixture.Api;
    }

    public sealed class Fixture : IAsyncLifetime
    {
        public ApiFactory Api { get; } = new();

        public Task InitializeAsync() => Task.CompletedTask;

        public async Task DisposeAsync() => await Api.DisposeAsync();
    }

    [Fact]
    public async Task Requests_need_a_key_and_the_right_role()
    {
        Assert.Equal(HttpStatusCode.Unauthorized, (await _api.Client(null).GetAsync(new Uri("/items", UriKind.Relative))).StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await _api.Client("wrong-key").GetAsync(new Uri("/items", UriKind.Relative))).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await _api.Client(ApiFactory.Viewer).GetAsync(new Uri("/items", UriKind.Relative))).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await _api.Client(ApiFactory.Viewer).PostAsJsonAsync("/runs", new { mode = "Regenerative" })).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await _api.Client(null).GetAsync(new Uri("/health", UriKind.Relative))).StatusCode);
    }

    [Fact]
    public async Task Run_then_page_through_orders_read_a_grid_pegging_and_capacity()
    {
        var planner = _api.Client(ApiFactory.Planner);
        var created = await planner.PostAsJsonAsync("/runs", new { mode = "Regenerative" });
        Assert.Equal(HttpStatusCode.Created, created.StatusCode);
        var run = (await created.Content.ReadFromJsonAsync<RunSummary>(Json))!;
        Assert.True(run.PlannedOrders > 100);

        var viewer = _api.Client(ApiFactory.Viewer);
        using var page1 = JsonDocument.Parse(await viewer.GetStringAsync(new Uri($"/runs/{run.Id}/planned-orders?item=SEAL-KIT&limit=5", UriKind.Relative)));
        Assert.Equal(5, page1.RootElement.GetProperty("items").GetArrayLength());
        Assert.Equal(5, page1.RootElement.GetProperty("nextOffset").GetInt32());
        using var past = JsonDocument.Parse(await viewer.GetStringAsync(new Uri($"/runs/{run.Id}/planned-orders?pastDue=true&limit=500", UriKind.Relative)));
        Assert.All(past.RootElement.GetProperty("items").EnumerateArray(), o => Assert.True(o.GetProperty("releasePastDue").GetBoolean()));
        Assert.Equal(200, past.RootElement.GetProperty("limit").GetInt32()); // capped by MaxPageSize

        using var grid = JsonDocument.Parse(await viewer.GetStringAsync(new Uri($"/runs/{run.Id}/records/BRG-6204", UriKind.Relative)));
        Assert.Equal(26, grid.RootElement.GetProperty("weeks").GetArrayLength());
        Assert.Equal(3, grid.RootElement.GetProperty("lowLevelCode").GetInt32());

        using var pegs = JsonDocument.Parse(await viewer.GetStringAsync(new Uri($"/runs/{run.Id}/pegging/PL-BRG-6204-01", UriKind.Relative)));
        Assert.True(pegs.RootElement.GetArrayLength() > 0);
        Assert.Equal(HttpStatusCode.NotFound, (await viewer.GetAsync(new Uri($"/runs/{run.Id}/pegging/PL-NOPE", UriKind.Relative))).StatusCode);

        using var overloaded = JsonDocument.Parse(await viewer.GetStringAsync(new Uri($"/runs/{run.Id}/capacity?overloaded=true", UriKind.Relative)));
        Assert.All(overloaded.RootElement.EnumerateArray(), r => Assert.True(r.GetProperty("loadHours").GetDecimal() > r.GetProperty("availableHours").GetDecimal()));

        using var messages = JsonDocument.Parse(await viewer.GetStringAsync(new Uri($"/runs/{run.Id}/messages?kind=RescheduleIn", UriKind.Relative)));
        Assert.All(messages.RootElement.GetProperty("items").EnumerateArray(), m => Assert.Equal("RescheduleIn", m.GetProperty("kind").GetString()));
    }

    [Fact]
    public async Task Demand_endpoint_validates_and_detects_duplicates()
    {
        var planner = _api.Client(ApiFactory.Planner);
        var bad = await planner.PostAsJsonAsync("/demands", new { id = "", item = "NOPE", quantity = 0 });
        Assert.Equal(HttpStatusCode.UnprocessableEntity, bad.StatusCode);
        using var problem = JsonDocument.Parse(await bad.Content.ReadAsStringAsync());
        Assert.True(problem.RootElement.GetProperty("errors").TryGetProperty("item", out _));

        var good = new { id = "SO-API-1", item = "CP-200", due = "2027-01-20", quantity = 3, kind = "SalesOrder" };
        Assert.Equal(HttpStatusCode.Created, (await planner.PostAsJsonAsync("/demands", good)).StatusCode);
        Assert.Equal(HttpStatusCode.Conflict, (await planner.PostAsJsonAsync("/demands", good)).StatusCode);
        Assert.Equal(HttpStatusCode.NoContent, (await planner.DeleteAsync(new Uri("/demands/SO-API-1", UriKind.Relative))).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await planner.DeleteAsync(new Uri("/demands/SO-API-1", UriKind.Relative))).StatusCode);
    }

    [Fact]
    public async Task Bom_endpoints_explode_and_answer_where_used()
    {
        var viewer = _api.Client(ApiFactory.Viewer);
        using var bom = JsonDocument.Parse(await viewer.GetStringAsync(new Uri("/items/BS-1X/bom?quantity=2", UriKind.Relative)));
        Assert.Contains(bom.RootElement.EnumerateArray(), r => r.GetProperty("component").GetString() == "CP-050" && r.GetProperty("extendedQuantity").GetDecimal() == 4);
        using var used = JsonDocument.Parse(await viewer.GetStringAsync(new Uri("/items/BRG-6204/where-used", UriKind.Relative)));
        Assert.Contains(used.RootElement.GetProperty("endItems").EnumerateArray(), e => e.GetString() == "BS-1X");
        Assert.Equal(HttpStatusCode.NotFound, (await viewer.GetAsync(new Uri("/items/NOPE/bom", UriKind.Relative))).StatusCode);
    }

    [Fact]
    public async Task Firm_through_the_api_and_old_runs_lose_their_grids()
    {
        var planner = _api.Client(ApiFactory.Planner);
        var first = (await (await planner.PostAsJsonAsync("/runs", new { mode = "Regenerative" })).Content.ReadFromJsonAsync<RunSummary>(Json))!;
        using var orders = JsonDocument.Parse(await planner.GetStringAsync(new Uri($"/runs/{first.Id}/planned-orders?item=CP-100-MTR&limit=1", UriKind.Relative)));
        var id = orders.RootElement.GetProperty("items")[0].GetProperty("id").GetString();
        var firm = await planner.PostAsync(new Uri($"/runs/{first.Id}/planned-orders/{id}/firm", UriKind.Relative), null);
        Assert.Equal(HttpStatusCode.OK, firm.StatusCode);
        Assert.Equal(HttpStatusCode.Conflict, (await planner.PostAsync(new Uri($"/runs/{first.Id}/planned-orders/{id}/firm", UriKind.Relative), null)).StatusCode);

        var second = (await (await planner.PostAsJsonAsync("/runs", new { mode = "NetChange" })).Content.ReadFromJsonAsync<RunSummary>(Json))!;
        Assert.Equal(HttpStatusCode.NotFound, (await planner.GetAsync(new Uri($"/runs/{first.Id}/records/CP-100", UriKind.Relative))).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await planner.GetAsync(new Uri($"/runs/{second.Id}/records/CP-100", UriKind.Relative))).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await planner.GetAsync(new Uri("/runs/99999", UriKind.Relative))).StatusCode);
    }
}
