using System.Net;
using System.Net.Http.Json;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using Promotions.Api;
using Promotions.Core.Catalogues;
using Promotions.Core.Domain;
using Promotions.Core.Returns;

namespace Promotions.Tests;

public sealed class ApiTests : IDisposable
{
    private readonly string _file = Path.Combine(Path.GetTempPath(), $"promotions-{Guid.NewGuid():N}.db");
    private readonly WebApplicationFactory<ApiClient> _factory;
    private readonly HttpClient _till;
    private readonly HttpClient _pricing;

    public ApiTests()
    {
        _factory = new WebApplicationFactory<ApiClient>().WithWebHostBuilder(b =>
            b.UseSetting("ConnectionStrings:Promotions", $"Data Source={_file}"));
        _till = Client("larkfield-till-demo");
        _pricing = Client("larkfield-pricing-demo");
    }

    private static BasketRequest Drinks => new([new("DRK-SMO", 2), new("DRK-WAT", 1)], Nation.England);

    public void Dispose()
    {
        _factory.Dispose();
        SqliteConnection.ClearAllPools();
        foreach (var suffix in new[] { "", "-wal", "-shm" })
        {
            File.Delete(_file + suffix);
        }
    }

    [Fact]
    public async Task Quote_prices_the_basket_and_explains()
    {
        var quote = await Read<QuoteResponse>(await _till.PostAsJsonAsync("/v1/quotes", Drinks, Json.Options));
        Assert.Equal(530, quote.Basket.TotalPence);
        Assert.True(quote.Basket.ProvenOptimal);
        Assert.Equal(1, quote.CatalogueVersion);
    }

    [Theory]
    [InlineData(null, "/v1/receipts/x", HttpStatusCode.Unauthorized)]
    [InlineData("wrong", "/v1/receipts/x", HttpStatusCode.Unauthorized)]
    [InlineData("larkfield-till-demo", "/v1/catalogue", HttpStatusCode.Forbidden)]
    [InlineData("larkfield-pricing-demo", "/v1/receipts/x", HttpStatusCode.Forbidden)]
    [InlineData("larkfield-till-demo", "/v1/receipts/x", HttpStatusCode.NotFound)]
    [InlineData(null, "/health", HttpStatusCode.OK)]
    public async Task Each_role_reaches_only_its_own_routes(string? key, string path, HttpStatusCode expected)
    {
        using var client = Client(key);
        Assert.Equal(expected, (await client.GetAsync(new Uri(path, UriKind.Relative))).StatusCode);
    }

    [Fact]
    public async Task Retried_sale_is_stored_once()
    {
        var replies = await Task.WhenAll(Enumerable.Range(0, 8).Select(_ => Sell(Drinks, "sale-1")));
        var receipts = await Task.WhenAll(replies.Select(Read<ReceiptResponse>));
        Assert.Single(receipts.Select(r => r.Id).Distinct());
        Assert.Single(replies, r => r.StatusCode == HttpStatusCode.Created);
    }

    [Fact]
    public async Task Reusing_a_key_for_another_basket_is_refused()
    {
        await Sell(Drinks, "sale-1");
        var other = await Sell(Drinks with { IsMember = true }, "sale-1");
        Assert.Equal(HttpStatusCode.UnprocessableEntity, other.StatusCode);
    }

    [Fact]
    public async Task Sale_without_a_key_is_refused() =>
        Assert.Equal(HttpStatusCode.BadRequest, (await _till.PostAsJsonAsync("/v1/receipts", Drinks, Json.Options)).StatusCode);

    [Theory]
    [InlineData("""{"lines":[],"nation":"england"}""")]
    [InlineData("""{"lines":[{"sku":"NOPE","quantity":1}],"nation":"england"}""")]
    [InlineData("""{"lines":[{"sku":"BEANS","quantity":1}],"nation":"france"}""")]
    [InlineData("""{"nation":"england"}""")]
    [InlineData("not json")]
    public async Task Bad_baskets_get_a_400(string body)
    {
        using var content = new StringContent(body, System.Text.Encoding.UTF8, "application/json");
        Assert.Equal(HttpStatusCode.BadRequest, (await _till.PostAsync(new Uri("/v1/quotes", UriKind.Relative), content)).StatusCode);
    }

    [Fact]
    public async Task Two_tills_returning_the_same_item_refund_it_once()
    {
        var sale = await Read<ReceiptResponse>(await Sell(Drinks, "sale-1"));
        var request = new ReturnRequest([1, 2], ReturnReason.ChangedMind);
        var replies = await Task.WhenAll(Enumerable.Range(0, 6).Select(_ =>
            _till.PostAsJsonAsync($"/v1/receipts/{sale.Id}/returns", request, Json.Options)));
        Assert.Single(replies, r => r.StatusCode == HttpStatusCode.OK);

        var after = await Read<ReceiptResponse>(await _till.GetAsync(new Uri($"/v1/receipts/{sale.Id}", UriKind.Relative)));
        Assert.Equal(435, after.RefundedPence);
        Assert.Equal([1, 2], after.ReturnedPositions);
    }

    [Fact]
    public async Task Return_uses_the_offers_of_the_day_of_sale()
    {
        var sale = await Read<ReceiptResponse>(await Sell(Drinks with { Lines = [new("DRK-SMO", 4)] }, "sale-1"));
        var catalogue = DemoCatalogue.Create();
        await Publish(catalogue with { Offers = [] }, 1);

        // Three smoothies on 3 for 2 cost £5.30, whatever is on offer now.
        var reply = await _till.PostAsJsonAsync(
            $"/v1/receipts/{sale.Id}/returns", new ReturnRequest([4], ReturnReason.ChangedMind), Json.Options);
        Assert.Equal(265, (await Read<Refund>(reply)).RefundPence);
    }

    [Fact]
    public async Task Second_editor_cannot_overwrite_the_first()
    {
        var catalogue = DemoCatalogue.Create();
        Assert.Equal(HttpStatusCode.OK, (await Publish(catalogue, 1)).StatusCode);
        Assert.Equal(HttpStatusCode.PreconditionFailed, (await Publish(catalogue, 1)).StatusCode);
        Assert.Equal((HttpStatusCode)428, (await Publish(catalogue, null)).StatusCode);
    }

    [Fact]
    public async Task Invalid_catalogue_is_not_published()
    {
        var catalogue = DemoCatalogue.Create();
        var reply = await Publish(catalogue with { Offers = [.. catalogue.Offers, catalogue.Offers[0]] }, 1);
        Assert.Equal(HttpStatusCode.BadRequest, reply.StatusCode);
        Assert.Contains("listed twice", await reply.Content.ReadAsStringAsync(), StringComparison.Ordinal);
    }

    [Fact]
    public async Task Impact_replays_past_sales_without_publishing()
    {
        await Sell(Drinks, "sale-1");
        await Sell(new BasketRequest([new("BEANS", 1)], Nation.England), "sale-2");
        var catalogue = DemoCatalogue.Create();
        var proposed = catalogue with { Offers = [.. catalogue.Offers.Where(o => o.Id != "DRINK-342")] };
        var impact = await Read<ImpactResponse>(await _pricing.PostAsJsonAsync("/v1/catalogue/impact", proposed, Json.Options));
        Assert.Equal((2, 635L, 730L, 0, 1), (impact.Baskets, impact.TakingsNowPence, impact.TakingsProposedPence, impact.Cheaper, impact.Dearer));
        Assert.Single((await _pricing.GetFromJsonAsync<List<object>>("/v1/catalogue/versions"))!);
    }

    [Theory]
    [InlineData("UPDATE receipts SET total_pence = 1")]
    [InlineData("UPDATE catalogue_versions SET note = 'x'")]
    [InlineData("DELETE FROM catalogue_versions")]
    [InlineData("UPDATE receipts SET refunded_pence = total_pence + 1")]
    public async Task Database_refuses_to_rewrite_history(string sql)
    {
        await Sell(Drinks, "sale-1");
        await using var connection = new SqliteConnection($"Data Source={_file}");
        await connection.OpenAsync();
        await using var command = connection.CreateCommand();
#pragma warning disable CA2100
        command.CommandText = sql;
#pragma warning restore CA2100
        await Assert.ThrowsAsync<SqliteException>(() => command.ExecuteNonQueryAsync());
    }

    private static async Task<T> Read<T>(HttpResponseMessage response)
    {
        Assert.True(response.IsSuccessStatusCode, await response.Content.ReadAsStringAsync());
        return (await response.Content.ReadFromJsonAsync<T>(Json.Options))!;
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

    private async Task<HttpResponseMessage> Sell(BasketRequest basket, string key)
    {
        using var request = new HttpRequestMessage(HttpMethod.Post, "/v1/receipts") { Content = JsonContent.Create(basket, options: Json.Options) };
        request.Headers.Add("Idempotency-Key", key);
        return await _till.SendAsync(request);
    }

    private async Task<HttpResponseMessage> Publish(Catalogue catalogue, int? basedOn)
    {
        using var request = new HttpRequestMessage(HttpMethod.Put, "/v1/catalogue")
        {
            Content = JsonContent.Create(new PublishRequest(catalogue, "test"), options: Json.Options),
        };
        if (basedOn is { } version)
        {
            request.Headers.TryAddWithoutValidation("If-Match", $"\"{version}\"");
        }

        return await _pricing.SendAsync(request);
    }
}
