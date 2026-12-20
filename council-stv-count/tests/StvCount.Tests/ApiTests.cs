using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;

namespace StvCount.Tests;

public sealed class CountFactory : WebApplicationFactory<Program>
{
    private readonly string _path = Path.Combine(Path.GetTempPath(), $"stv-api-{Guid.NewGuid():N}.db");

    public HttpClient As(string? who)
    {
        var client = CreateClient();
        if (who is not null)
        {
            client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", who);
        }

        return client;
    }

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseEnvironment("Testing");
        builder.UseSetting("Database:Path", _path);
        (string Name, string Role)[] officials =
            [("scanner", "scanner"), ("morag", "adjudicator"), ("callum", "adjudicator"), ("officer", "returning-officer")];
        for (var i = 0; i < officials.Length; i++)
        {
            builder.UseSetting($"Access:Officials:{i}:Name", officials[i].Name);
            builder.UseSetting($"Access:Officials:{i}:Role", officials[i].Role);
            builder.UseSetting(
                $"Access:Officials:{i}:TokenSha256", Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(officials[i].Name))));
        }
    }

    protected override void Dispose(bool disposing)
    {
        base.Dispose(disposing);
        using (var connection = new SqliteConnection($"Data Source={_path}"))
        {
            SqliteConnection.ClearPool(connection);
        }

        File.Delete(_path);
    }
}

public sealed class ApiTests(CountFactory factory) : IClassFixture<CountFactory>
{
    private async Task<long> CreateAsync(string ward, int papers)
    {
        var response = await factory.As("officer").PostAsJsonAsync("/contests", new
        {
            council = "Testshire",
            ward,
            seats = 2,
            verifiedPapers = papers,
            candidates = new[] { new { name = "Ann" }, new { name = "Bo" }, new { name = "Cy" }, new { name = "Di" } },
        });
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        return (await response.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetInt64();
    }

    private static object Batch(params string[][] papers) => new
    {
        batchNumber = 1,
        declaredPapers = papers.Length,
        papers = papers.Select((m, i) => new { paperNumber = $"P{i}", marks = m }),
    };

    [Theory]
    [InlineData(null, HttpStatusCode.Unauthorized)]
    [InlineData("nobody", HttpStatusCode.Unauthorized)]
    [InlineData("scanner", HttpStatusCode.Forbidden)]
    [InlineData("morag", HttpStatusCode.Forbidden)]
    public async Task OnlyTheReturningOfficer_CanStartACount(string? who, HttpStatusCode expected) =>
        Assert.Equal(expected, (await factory.As(who).PostAsync(new Uri("/contests/1/counts", UriKind.Relative), null)).StatusCode);

    [Fact]
    public async Task AWholeCount_FromScanToPublishedResult()
    {
        var id = await CreateAsync("Pier", 9);
        var scan = await factory.As("scanner").PostAsJsonAsync($"/contests/{id}/batches", Batch(
            ["1", "2", "", ""], ["1", "2", "", ""], ["1", "2", "", ""], ["1", "", "2", ""],
            ["", "1", "", ""], ["", "", "1", ""], ["", "", "1", ""], ["", "", "", "1"], ["X", "", "", ""]));
        Assert.Equal(HttpStatusCode.Created, scan.StatusCode);

        var officer = factory.As("officer");
        Assert.Equal(HttpStatusCode.Conflict, (await officer.PostAsync(new Uri($"/contests/{id}/counts", UriKind.Relative), null)).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await factory.As(null).GetAsync(new Uri($"/results/{id}", UriKind.Relative))).StatusCode);

        string[] annFirst = ["Ann"];
        foreach (var adjudicator in new[] { "morag", "callum" })
        {
            var ruling = await factory.As(adjudicator).PostAsJsonAsync($"/contests/{id}/papers/P8/rulings", new { preferences = annFirst });
            Assert.Equal(HttpStatusCode.OK, ruling.StatusCode);
        }

        (await officer.PostAsync(new Uri($"/contests/{id}/counts", UriKind.Relative), null)).EnsureSuccessStatusCode();
        (await officer.PostAsync(new Uri($"/contests/{id}/declaration", UriKind.Relative), null)).EnsureSuccessStatusCode();

        var result = await factory.As(null).GetFromJsonAsync<JsonElement>($"/results/{id}");
        var count = result.GetProperty("count");
        Assert.Equal(9, count.GetProperty("validPapers").GetInt32());
        Assert.Equal("Ann", count.GetProperty("elected")[0].GetString());
        Assert.Equal("5.00000", count.GetProperty("stages")[0].GetProperty("votes").GetProperty("Ann").GetString());
        Assert.StartsWith("4 2\n", await factory.As(null).GetStringAsync(new Uri($"/results/{id}/papers.blt", UriKind.Relative)), StringComparison.Ordinal);
        Assert.True((await officer.GetFromJsonAsync<JsonElement>($"/contests/{id}/audit")).GetProperty("chainIntact").GetBoolean());
    }

    [Fact]
    public async Task Refusals_AreProblemDetailsWithAReason()
    {
        var id = await CreateAsync("Harbour", 5);
        var response = await factory.As("scanner").PostAsJsonAsync($"/contests/{id}/batches", Batch(["1", "2"]));

        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        Assert.Contains("boxes", (await response.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("detail").GetString(), StringComparison.Ordinal);
        var duplicate = await factory.As("officer").PostAsJsonAsync("/contests", new
        {
            council = "Testshire",
            ward = "Harbour",
            seats = 1,
            verifiedPapers = 1,
            candidates = new[] { new { name = "Ann" }, new { name = "Bo" } },
        });
        Assert.Equal(HttpStatusCode.Conflict, duplicate.StatusCode);
    }

    [Fact]
    public async Task TheApiDescribesItself()
    {
        var document = await factory.As(null).GetFromJsonAsync<JsonElement>("/openapi/v1.json");
        Assert.True(document.GetProperty("paths").TryGetProperty("/contests/{id}/lots", out _));
    }
}
