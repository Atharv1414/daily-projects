using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;
using AdDecisioning.Api.Endpoints;
using AdDecisioning.Application.Services;
using AdDecisioning.Domain;

namespace AdDecisioning.Tests;

public sealed class ApiTests : IAsyncLifetime, IDisposable
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Converters = { new JsonStringEnumConverter() } };
    private readonly ApiFactory _factory = new();

    public Task InitializeAsync() => Task.CompletedTask;

    public async Task DisposeAsync() => await _factory.DisposeAsync();

    public void Dispose() => _factory.Dispose();

    private static AdRequestDto Req(string id, string household = "hh-api", string genre = "drama", int pod = 90) =>
        new(id, household, "London", Device.ConnectedTv, "drama-12", genre, AgeRating.Fifteen, false, BreakPosition.MidRoll, pod, 5);

    private static async Task<DecisionResponse> DecideAsync(HttpClient client, AdRequestDto request, bool explain = false)
    {
        var response = await client.PostAsJsonAsync($"/v1/decisions{(explain ? "?explain=true" : string.Empty)}", request, Json);
        response.EnsureSuccessStatusCode();
        return (await response.Content.ReadFromJsonAsync<DecisionResponse>(Json))!;
    }

    [Theory]
    [InlineData(null, HttpStatusCode.Unauthorized)]
    [InlineData("wrong-key", HttpStatusCode.Unauthorized)]
    [InlineData(ApiFactory.Viewer, HttpStatusCode.Forbidden)]
    [InlineData(ApiFactory.Player, HttpStatusCode.OK)]
    public async Task Decisions_RequireThePlayerRole(string? key, HttpStatusCode expected)
    {
        var response = await _factory.Client(key).PostAsJsonAsync("/v1/decisions", Req("auth-" + expected), Json);
        Assert.Equal(expected, response.StatusCode);
    }

    [Fact]
    public async Task DecisionThenBeacons_ShowUpInTheDeliveryReport_Once()
    {
        var player = _factory.Client(ApiFactory.Player);
        var d = await DecideAsync(player, Req("rt-1"));
        Assert.NotEmpty(d.Ads);
        Assert.Equal("larkfield-building-society", d.Ads[0].Advertiser.ToLowerInvariant().Replace(' ', '-'));

        var beacons = new BeaconBatchDto(d.Ads.Select(a => new BeaconDto(d.DecisionId, a.Slot)).ToList());
        Assert.Equal(HttpStatusCode.Accepted, (await player.PostAsJsonAsync("/v1/beacons", beacons, Json)).StatusCode);
        Assert.Equal(HttpStatusCode.Accepted, (await player.PostAsJsonAsync("/v1/beacons", beacons, Json)).StatusCode);
        await _factory.FlushAsync();

        var report = await _factory.Client(ApiFactory.Viewer).GetFromJsonAsync<DeliveryReport>("/v1/reports/delivery", Json);
        Assert.Equal(d.Ads.Count, report!.Impressions);
        Assert.Equal(d.Ads.Sum(a => a.PriceMillipence) / 100_000m, report.RevenuePounds);
        Assert.Equal(0, report.OpenReservations);
    }

    [Fact]
    public async Task RetriedRequestId_GetsTheSameBreak()
    {
        var player = _factory.Client(ApiFactory.Player);
        var first = await DecideAsync(player, Req("retry-1"));
        var second = await DecideAsync(player, Req("retry-1"));
        Assert.Equal(first.DecisionId, second.DecisionId);
        Assert.Equal(first.Ads.Select(a => a.CreativeId), second.Ads.Select(a => a.CreativeId));
    }

    [Fact]
    public async Task Trace_IsOnlyForTraffickers()
    {
        Assert.Null((await DecideAsync(_factory.Client(ApiFactory.Player), Req("tr-1"), explain: true)).Trace);

        var preview = await DecideAsync(_factory.Client(ApiFactory.Trafficker), Req("tr-2", genre: "kids") with { ChildrensContent = true, Rating = AgeRating.U }, explain: true);
        var trace = preview.Trace!.ToDictionary(t => t.LineItemId, t => t.Outcome);
        Assert.Equal(21, trace.Count);
        Assert.Equal("ProtectedAudience", trace["std-gin-gifts"]);
        Assert.Equal("ProtectedAudience", trace["gua-burger-late"]);
        Assert.Equal("Genre", trace["spon-drama-larkfield"]);
        Assert.DoesNotContain(preview.Ads, a => a.LineItemId is "std-gin-gifts" or "std-bet-football" or "gua-burger-late");
    }

    [Fact]
    public async Task InvalidRequest_Is422WithReasons()
    {
        var response = await _factory.Client(ApiFactory.Player).PostAsJsonAsync("/v1/decisions", Req("bad", pod: 1000) with { HouseholdId = "" }, Json);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        var body = await response.Content.ReadAsStringAsync();
        Assert.Contains("maxPodSeconds", body, StringComparison.Ordinal);
        Assert.Contains("householdId", body, StringComparison.Ordinal);
    }

    [Fact]
    public async Task BeaconForUnknownSlot_IsIgnored()
    {
        var player = _factory.Client(ApiFactory.Player);
        var response = await player.PostAsJsonAsync("/v1/beacons", new BeaconBatchDto([new BeaconDto("dec_nope", 1)]), Json);
        Assert.Equal(HttpStatusCode.Accepted, response.StatusCode);
        await _factory.FlushAsync();
        var report = await _factory.Client(ApiFactory.Viewer).GetFromJsonAsync<DeliveryReport>("/v1/reports/delivery", Json);
        Assert.Equal(0, report!.Impressions);

        var empty = await player.PostAsJsonAsync("/v1/beacons", new BeaconBatchDto([]), Json);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, empty.StatusCode);
    }

    [Fact]
    public async Task LineItems_CreateValidateAndOptimisticConcurrency()
    {
        var traffic = _factory.Client(ApiFactory.Trafficker);
        var line = Build.Line("std-new-cinema", category: AdCategory.Entertainment, cpm: 1700, goal: 5_000, lengths: [20]);
        Assert.Equal(HttpStatusCode.Created, (await traffic.PostAsJsonAsync("/v1/line-items", line, Json)).StatusCode);
        Assert.Equal(HttpStatusCode.Conflict, (await traffic.PostAsJsonAsync("/v1/line-items", line, Json)).StatusCode);

        var bad = line with { Id = "Bad Id", Creatives = [new Creative("x", 17)] };
        var badResponse = await traffic.PostAsJsonAsync("/v1/line-items", bad, Json);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, badResponse.StatusCode);
        Assert.Contains("creative lengths", await badResponse.Content.ReadAsStringAsync(), StringComparison.Ordinal);

        using var put1 = new HttpRequestMessage(HttpMethod.Put, "/v1/line-items/std-new-cinema") { Content = JsonContent.Create(line with { CpmPence = 1800 }, options: Json) };
        put1.Headers.TryAddWithoutValidation("If-Match", "\"1\"");
        Assert.Equal(HttpStatusCode.OK, (await traffic.SendAsync(put1)).StatusCode);

        using var put2 = new HttpRequestMessage(HttpMethod.Put, "/v1/line-items/std-new-cinema") { Content = JsonContent.Create(line with { CpmPence = 1900 }, options: Json) };
        put2.Headers.TryAddWithoutValidation("If-Match", "\"1\"");
        Assert.Equal(HttpStatusCode.PreconditionFailed, (await traffic.SendAsync(put2)).StatusCode);

        Assert.Equal(HttpStatusCode.Forbidden, (await _factory.Client(ApiFactory.Viewer).PostAsJsonAsync("/v1/line-items", line with { Id = "std-other" }, Json)).StatusCode);
    }

    [Fact]
    public async Task PausedLine_IsNotServed()
    {
        var traffic = _factory.Client(ApiFactory.Trafficker);
        using var pause = new HttpRequestMessage(HttpMethod.Post, "/v1/line-items/spon-drama-larkfield/pause");
        pause.Headers.TryAddWithoutValidation("If-Match", "\"1\"");
        Assert.Equal(HttpStatusCode.OK, (await traffic.SendAsync(pause)).StatusCode);

        var d = await DecideAsync(_factory.Client(ApiFactory.Player), Req("paused-1"));
        Assert.DoesNotContain(d.Ads, a => a.LineItemId == "spon-drama-larkfield");
    }

    [Fact]
    public async Task TraffickerCanReadAStoredDecision()
    {
        var d = await DecideAsync(_factory.Client(ApiFactory.Player), Req("read-1"));
        await _factory.FlushAsync();
        var stored = await _factory.Client(ApiFactory.Trafficker).GetAsync($"/v1/decisions/{d.DecisionId}");
        Assert.Equal(HttpStatusCode.OK, stored.StatusCode);
        Assert.Contains("read-1", await stored.Content.ReadAsStringAsync(), StringComparison.Ordinal);
        Assert.Equal(HttpStatusCode.NotFound, (await _factory.Client(ApiFactory.Trafficker).GetAsync("/v1/decisions/dec_missing")).StatusCode);
    }
}
