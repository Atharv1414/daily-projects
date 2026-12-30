using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Cgt.Application;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;

namespace Cgt.Tests;

public sealed class ApiTests : IDisposable
{
    private const string Header = "Trade date,Reference,Action,ISIN,Units,Value (GBP),Charges (GBP),Account\n";
    private static readonly string Code = ImportTests.Code("GB00PENTLA0");

    private readonly string path = Path.Combine(Path.GetTempPath(), $"cgt-{Guid.NewGuid():N}.db");
    private readonly WebApplicationFactory<Program> factory;
    private readonly HttpClient marsh;
    private readonly HttpClient okoro;
    private readonly HttpClient desk;

    public ApiTests()
    {
        factory = new WebApplicationFactory<Program>().WithWebHostBuilder(b => b
            .UseEnvironment("Testing")
            .UseSetting("ConnectionStrings:Cgt", $"Data Source={path}"));
        marsh = Client("demo-marsh");
        okoro = Client("demo-okoro");
        desk = Client("demo-desk");
    }

    public void Dispose()
    {
        factory.Dispose();
        SqliteConnection.ClearAllPools();
        foreach (var file in new[] { path, path + "-wal", path + "-shm" })
        {
            File.Delete(file);
        }
    }

    [Fact]
    public async Task ARebuyAfterTheYearEnd_IsExplainedAgainstWhatWasFiled()
    {
        await NewInvestor();
        await marsh.PutAsJsonAsync("/investors/jo/years/2024-25/income", new { taxableIncome = 60_000 });
        await Load($"04/05/2021,1,Bought,{Code},1000,1000,0,GIA\n01/04/2025,2,Sold,{Code},1000,11000,0,GIA\n");
        var filed = await marsh.PostAsJsonAsync("/investors/jo/years/2024-25/filed", new { asAt = "2025-04-05" });
        Assert.Equal(HttpStatusCode.Created, filed.StatusCode);

        await Load($"20/04/2025,3,Bought,{Code},1000,10500,0,GIA\n");
        var report = await marsh.GetFromJsonAsync<JsonElement>("/investors/jo/years/2024-25/amendment?asAt=2025-05-31");

        Assert.True(report.GetProperty("hasChanged").GetBoolean());
        Assert.Equal((1680m, 0m), (report.GetProperty("taxFiled").GetDecimal(), report.GetProperty("taxNow").GetDecimal()));
        Assert.Equal("1,000 bought 2025-04-20", report.GetProperty("changes")[0].GetProperty("matchedWithNow").GetString());

        // Filing again keeps both versions; filing with nothing new does not add a third.
        Assert.Equal(HttpStatusCode.Created, (await marsh.PostAsJsonAsync("/investors/jo/years/2024-25/filed", new { asAt = "2025-05-31" })).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await marsh.PostAsJsonAsync("/investors/jo/years/2024-25/filed", new { asAt = "2025-05-31" })).StatusCode);
    }

    [Fact]
    public async Task LoadingAFileTwice_AddsNothing_AndAChangedLineIsRefused()
    {
        await NewInvestor();
        var line = $"04/05/2021,1,Bought,{Code},1000,1000,0,GIA\n";
        Assert.Equal(1, (await Json(await Load(line))).GetProperty("loaded").GetInt32());

        var again = await Json(await Load(line + $"05/05/2021,2,Bought,{Code},5,5,0,GIA\n"));
        Assert.Equal((1, 1), (again.GetProperty("loaded").GetInt32(), again.GetProperty("alreadyLoaded").GetInt32()));

        var changed = await Load($"04/05/2021,1,Bought,{Code},999,1000,0,GIA\n06/05/2021,3,Bought,{Code},5,5,0,GIA\n");
        Assert.Equal(HttpStatusCode.UnprocessableEntity, changed.StatusCode);
        var holdings = await marsh.GetFromJsonAsync<JsonElement>("/investors/jo/holdings");
        Assert.Equal(1005m, holdings[0].GetProperty("shares").GetDecimal());
    }

    [Fact]
    public async Task AGapInTheRecords_SaysWhereToLook_AndIsFixedByTheMissingPurchase()
    {
        await NewInvestor();
        await Load($"04/05/2021,1,Bought,{Code},100,100,0,GIA\n01/07/2024,2,Sold,{Code},150,400,0,GIA\n");

        var response = await marsh.GetAsync("/investors/jo/years/2024-25");
        Assert.Equal(HttpStatusCode.Conflict, response.StatusCode);
        var gap = await Json(response);
        Assert.Equal((50m, "2024-07-01"), (gap.GetProperty("missingShares").GetDecimal(), gap.GetProperty("date").GetString()));

        await Load($"04/05/2022,3,Bought,{Code},50,60,0,GIA\n");
        Assert.Equal(240m, (await marsh.GetFromJsonAsync<JsonElement>("/investors/jo/years/2024-25")).GetProperty("gains").GetDecimal());
    }

    [Fact]
    public async Task AWrongTrade_IsStruckOut_NotDeleted()
    {
        await NewInvestor();
        await Load($"04/05/2021,1,Bought,{Code},100,100,0,GIA\n04/05/2021,2,Bought,{Code},100,900,0,GIA\n");

        Assert.Equal(HttpStatusCode.UnprocessableEntity, (await marsh.PostAsJsonAsync("/investors/jo/voids", new { tradeId = "harbourline/2", reason = " " })).StatusCode);
        Assert.Equal(HttpStatusCode.NoContent, (await marsh.PostAsJsonAsync("/investors/jo/voids", new { tradeId = "harbourline/2", reason = "duplicate contract note" })).StatusCode);

        Assert.Equal(100m, (await marsh.GetFromJsonAsync<JsonElement>("/investors/jo/holdings"))[0].GetProperty("cost").GetDecimal());
        using var connection = new SqliteConnection($"Data Source={path}");
        connection.Open();
        using var command = connection.CreateCommand();
        command.CommandText = "DELETE FROM trades";
        Assert.Contains("append-only", Assert.Throws<SqliteException>(() => command.ExecuteNonQuery()).Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task CorporateActions_ReachEveryHolder_AndOnlyOperationsCanAddThem()
    {
        await NewInvestor();
        await Load($"04/05/2021,1,Bought,{Code},100,100,0,GIA\n");
        var split = new { security = Code, date = "2023-01-09", kind = "split", newShares = 3, oldShares = 2 };

        Assert.Equal(HttpStatusCode.Forbidden, (await marsh.PostAsJsonAsync("/corporate-actions", split)).StatusCode);
        Assert.Equal(HttpStatusCode.Created, (await desk.PostAsJsonAsync("/corporate-actions", split)).StatusCode);
        Assert.Equal(HttpStatusCode.Conflict, (await desk.PostAsJsonAsync("/corporate-actions", split)).StatusCode);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, (await desk.PostAsJsonAsync("/corporate-actions", split with { kind = "distribution" })).StatusCode);

        Assert.Equal(150m, (await marsh.GetFromJsonAsync<JsonElement>("/investors/jo/holdings"))[0].GetProperty("shares").GetDecimal());
    }

    [Fact]
    public async Task AnotherAdvisersClient_LooksLikeNobody()
    {
        await NewInvestor();

        Assert.Equal(HttpStatusCode.NotFound, (await okoro.GetAsync("/investors/jo/holdings")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await marsh.GetAsync("/investors/nobody/holdings")).StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await Client("guess").GetAsync("/investors/jo/holdings")).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await factory.CreateClient().GetAsync("/health")).StatusCode);
    }

    [Fact]
    public async Task Allowance_AndWhatIf()
    {
        await NewInvestor();
        await Load($"04/05/2021,1,Bought,{Code},10000,10000,0,GIA\n");

        var allowance = await marsh.GetFromJsonAsync<JsonElement>($"/investors/jo/allowance?security={Code}&date=2025-06-02&price=3");
        Assert.Equal((3000m, "1500"), (allowance.GetProperty("exemptAmountLeft").GetDecimal(), allowance.GetProperty("mostShares").GetString()));

        var response = await marsh.PostAsJsonAsync("/investors/jo/what-if", new { kind = "Sell", security = Code, date = "2025-06-02", shares = 1500, price = 3 });
        var result = await Json(response);
        Assert.Equal((3000m, 0m), (result.GetProperty("gainChange").GetDecimal(), result.GetProperty("taxAfter").GetProperty("highest").GetDecimal()));

        // Nothing was saved by asking.
        Assert.Equal(0, (await marsh.GetFromJsonAsync<JsonElement>("/investors/jo/years")).GetArrayLength());
    }

    [Fact]
    public async Task ManyLoadsAtOnce_KeepEachTradeOnce()
    {
        await NewInvestor();
        var lines = string.Concat(Enumerable.Range(1, 40).Select(i => $"04/05/2021,{i},Bought,{Code},1,1,0,GIA\n"));

        var responses = await Task.WhenAll(Enumerable.Range(0, 8).Select(_ => Load(lines)));

        Assert.All(responses, r => Assert.Equal(HttpStatusCode.OK, r.StatusCode));
        var loaded = 0;
        foreach (var response in responses)
        {
            loaded += (await Json(response)).GetProperty("loaded").GetInt32();
        }

        Assert.Equal(40, loaded);
        Assert.Equal(40, factory.Services.GetRequiredService<SqliteStore>().Ledger("jo").Trades.Count);
    }

    private static async Task<JsonElement> Json(HttpResponseMessage response) => await response.Content.ReadFromJsonAsync<JsonElement>();

    private HttpClient Client(string key)
    {
        var client = factory.CreateClient();
        client.DefaultRequestHeaders.Add("X-Api-Key", key);
        return client;
    }

    private Task<HttpResponseMessage> Load(string lines) => marsh.PostAsync("/investors/jo/imports/harbourline", new StringContent(Header + lines));

    private async Task NewInvestor() => Assert.Equal(HttpStatusCode.Created, (await marsh.PostAsJsonAsync("/investors", new { id = "jo", name = "Jo Example" })).StatusCode);
}
