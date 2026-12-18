using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using OrderSaga.Domain;

namespace OrderSaga.Tests;

/// <summary>The real API with its hosted worker, over a temp database, with fault injection off.</summary>
public sealed class ApiFactory : WebApplicationFactory<Program>
{
    private readonly string _path = Path.Combine(Path.GetTempPath(), $"ordersaga-api-{Guid.NewGuid():N}.db");

    public const string ShopKey = "demo-shop-key";
    public const string OpsKey = "demo-ops-key";

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);
        builder.UseSetting("OrderSaga:ConnectionString", $"Data Source={_path};Pooling=False");
        builder.UseSetting("OrderSaga:PollIntervalMs", "20");
        builder.UseSetting("Faults:Enabled", "false");
    }

    public HttpClient Client(string key)
    {
        var client = CreateClient();
        client.DefaultRequestHeaders.Add("X-Api-Key", key);
        return client;
    }

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        SqliteConnection.ClearAllPools();
        foreach (var suffix in new[] { string.Empty, "-wal", "-shm" })
        {
            File.Delete(_path + suffix);
        }
    }
}

public class ApiTests(ApiFactory factory) : IClassFixture<ApiFactory>
{
    private static readonly OrderRequest Basket = new("cust-api", [new("LH-TEAPOT", 1), new("LH-LINEN-TT", 1)], "yo1 7hh", "tok_api");

    private static HttpRequestMessage Post(object body, string? key)
    {
        var message = new HttpRequestMessage(HttpMethod.Post, "/orders") { Content = JsonContent.Create(body) };
        if (key is not null)
        {
            message.Headers.Add("Idempotency-Key", key);
        }

        return message;
    }

    [Fact]
    public async Task NoApiKey_Is401()
    {
        var response = await factory.CreateClient().SendAsync(Post(Basket, "k"));
        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
    }

    [Fact]
    public async Task MissingIdempotencyKey_Is422()
    {
        var response = await factory.Client(ApiFactory.ShopKey).SendAsync(Post(Basket, null));
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
    }

    [Fact]
    public async Task InvalidBasket_Is422WithFieldErrors()
    {
        var bad = new OrderRequest("cust-api", [new("LH-TEAPOT", 50)], "nowhere", "tok_api");
        var response = await factory.Client(ApiFactory.ShopKey).SendAsync(Post(bad, Guid.NewGuid().ToString()));
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        var body = await response.Content.ReadFromJsonAsync<JsonElement>();
        Assert.True(body.GetProperty("errors").TryGetProperty("deliveryPostcode", out _));
    }

    [Fact]
    public async Task PlaceReplayAndComplete_EndToEnd()
    {
        var client = factory.Client(ApiFactory.ShopKey);
        var key = Guid.NewGuid().ToString();
        var first = await client.SendAsync(Post(Basket, key));
        Assert.Equal(HttpStatusCode.Accepted, first.StatusCode);
        var placed = await first.Content.ReadFromJsonAsync<JsonElement>();
        var id = placed.GetProperty("id").GetGuid();
        Assert.Equal("£56.00", placed.GetProperty("total").GetString());

        var replay = await client.SendAsync(Post(Basket, key));
        Assert.Equal(HttpStatusCode.OK, replay.StatusCode);
        Assert.Equal(id, (await replay.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetGuid());

        // The hosted worker drives the saga in the background.
        var status = string.Empty;
        for (var i = 0; i < 200 && status != "Completed"; i++)
        {
            await Task.Delay(25);
            status = (await client.GetFromJsonAsync<JsonElement>($"/orders/{id}")).GetProperty("status").GetString()!;
        }

        Assert.Equal("Completed", status);
        var timeline = await client.GetFromJsonAsync<JsonElement>($"/orders/{id}/timeline");
        Assert.Equal(7, timeline.GetArrayLength());
    }

    [Fact]
    public async Task UnknownOrder_Is404()
    {
        var response = await factory.Client(ApiFactory.ShopKey).GetAsync($"/orders/{Guid.NewGuid()}");
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task OpsEndpoints_NeedOpsRole()
    {
        Assert.Equal(HttpStatusCode.Forbidden, (await factory.Client(ApiFactory.ShopKey).GetAsync("/ops/stats")).StatusCode);
        var stats = await factory.Client(ApiFactory.OpsKey).GetFromJsonAsync<JsonElement>("/ops/stats");
        Assert.Equal(JsonValueKind.Object, stats.GetProperty("byStatus").ValueKind);
        var audit = await factory.Client(ApiFactory.OpsKey).GetFromJsonAsync<JsonElement>("/ops/invariants");
        Assert.True(audit.GetProperty("holds").GetBoolean());
    }
}
