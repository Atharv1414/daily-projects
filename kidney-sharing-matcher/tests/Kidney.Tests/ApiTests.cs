using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Kidney.Application;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;

namespace Kidney.Tests;

public sealed class ApiTests : IDisposable
{
    private readonly string _path = Path.Combine(Path.GetTempPath(), $"api-{Guid.NewGuid():N}.db");
    private readonly WebApplicationFactory<Api.ApiKeyHandler> _factory;

    public ApiTests() => _factory = new WebApplicationFactory<Api.ApiKeyHandler>().WithWebHostBuilder(b =>
    {
        b.UseEnvironment("Testing");
        b.UseSetting("ConnectionStrings:Scheme", $"Data Source={_path}");
    });

    public void Dispose()
    {
        _factory.Dispose();
        SqliteConnection.ClearAllPools();
        foreach (var file in Directory.GetFiles(Path.GetTempPath(), Path.GetFileName(_path) + "*"))
        {
            File.Delete(file);
        }
    }

    private HttpClient As(string key)
    {
        var client = _factory.CreateClient();
        client.DefaultRequestHeaders.Add("X-Api-Key", key);
        return client;
    }

    private static NewParticipant Entry(string id, string centre, string donor, string patient) =>
        new(id, centre, donor, "A1 A2 B7 B8 DR1 DR4", 45, patient, "A1 A2 B7 B8 DR1 DR4", "B44");

    [Theory]
    [InlineData(null)]
    [InlineData("wrong")]
    public async Task Without_a_good_key_nothing_is_shown(string? key)
    {
        using var client = key is null ? _factory.CreateClient() : As(key);
        Assert.Equal(HttpStatusCode.Unauthorized, (await client.GetAsync(new Uri("/runs/1", UriKind.Relative))).StatusCode);
    }

    [Fact]
    public async Task A_whole_run_from_registration_to_closing()
    {
        using var ashport = As("demo-ashport");
        using var brackwell = As("demo-brackwell");
        using var national = As("demo-national");
        (await ashport.PostAsJsonAsync("/entries", Entry("P1", "Ashport", "A", "B"))).EnsureSuccessStatusCode();
        (await brackwell.PostAsJsonAsync("/entries", Entry("P2", "Brackwell", "B", "A"))).EnsureSuccessStatusCode();

        Assert.Equal(HttpStatusCode.Forbidden, (await ashport.PostAsync(new Uri("/runs", UriKind.Relative), null)).StatusCode);
        var started = await national.PostAsync(new Uri("/runs", UriKind.Relative), null);
        Assert.Equal(HttpStatusCode.Created, started.StatusCode);
        var run = (await started.Content.ReadFromJsonAsync<JsonElement>())!;
        Assert.Equal(2, run.GetProperty("transplants").GetInt32());

        var verdict = await (await national.PostAsync(new Uri("/runs/1/verify", UriKind.Relative), null)).Content.ReadFromJsonAsync<JsonElement>();
        Assert.True(verdict.GetProperty("holds").GetBoolean());
        var proof = await national.GetFromJsonAsync<JsonElement>("/runs/1/certificate");
        Assert.Equal(5, proof.GetProperty("goals").GetArrayLength());

        var seen = await ashport.GetStringAsync(new Uri("/runs/1", UriKind.Relative));
        Assert.Contains("P1", seen, StringComparison.Ordinal);
        Assert.DoesNotContain("P2", seen, StringComparison.Ordinal);

        (await national.PostAsync(new Uri("/exchanges/1/complete?version=1", UriKind.Relative), null)).EnsureSuccessStatusCode();
        Assert.Equal(HttpStatusCode.Conflict, (await national.PostAsync(new Uri("/exchanges/1/complete?version=1", UriKind.Relative), null)).StatusCode);
        (await national.PostAsync(new Uri("/runs/1/close", UriKind.Relative), null)).EnsureSuccessStatusCode();
    }

    [Fact]
    public async Task Mistakes_come_back_as_problem_details()
    {
        using var ashport = As("demo-ashport");
        var bad = await ashport.PostAsJsonAsync("/entries", Entry("P1", "Ashport", "Z", "B"));
        Assert.Equal(HttpStatusCode.BadRequest, bad.StatusCode);
        Assert.Equal("application/problem+json", bad.Content.Headers.ContentType!.MediaType);
        Assert.Equal(HttpStatusCode.NotFound, (await ashport.PostAsJsonAsync("/entries", Entry("P1", "Brackwell", "A", "B"))).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await ashport.GetAsync(new Uri("/entries/nobody", UriKind.Relative))).StatusCode);
    }

    [Fact]
    public async Task The_api_describes_itself()
    {
        using var client = _factory.CreateClient();
        var text = await client.GetStringAsync(new Uri("/openapi/v1.json", UriKind.Relative));
        Assert.Contains("/runs/{id}/certificate", text, StringComparison.Ordinal);
    }
}
