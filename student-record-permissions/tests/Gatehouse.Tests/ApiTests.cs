using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.Data.Sqlite;

namespace Gatehouse.Tests;

public sealed class ApiTests : IDisposable
{
    private readonly string _path = Path.Combine(Path.GetTempPath(), $"gatehouse-api-{Guid.NewGuid():N}.db");
    private readonly WebApplicationFactory<Program> _factory;
    private readonly HttpClient _reader;
    private readonly HttpClient _writer;
    private readonly HttpClient _admin;

    public ApiTests()
    {
        _factory = new WebApplicationFactory<Program>().WithWebHostBuilder(b => b.UseEnvironment("Development").UseSetting("Gatehouse:Database", _path));
        _reader = Client("demo-reader");
        _writer = Client("demo-writer");
        _admin = Client("demo-admin");
    }

    public void Dispose()
    {
        _factory.Dispose();
        SqliteConnection.ClearAllPools();
        foreach (var suffix in new[] { "", "-wal", "-shm" })
        {
            File.Delete(_path + suffix);
        }
    }

    [Fact]
    public async Task Keys_DecideWhatAClientMayDo()
    {
        var check = new { subject = "user:a", permission = "view_profile", resource = "student:s1" };
        Assert.Equal(HttpStatusCode.Unauthorized, (await _factory.CreateClient().PostAsJsonAsync("/check", check)).StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await Client("wrong").PostAsJsonAsync("/check", check)).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await _reader.PostAsJsonAsync("/relationships", new { changes = Array.Empty<object>() })).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await _writer.PutAsJsonAsync("/schema", new { rules = "type user" })).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await _factory.CreateClient().GetAsync("/health")).StatusCode);
    }

    [Fact]
    public async Task WholeStory_PublishWriteCheckExplainReview()
    {
        await Publish();
        var token = await Write("put", "student:s1#tutor@user:tess", "student:s1#college@college:n", "college:n#principal@user:pat");
        var body = new { subject = "user:tess", permission = "view_attendance", resource = "student:s1", freshness = new { atLeast = token } };

        var check = await Json(await _reader.PostAsJsonAsync("/check", body));
        Assert.True(check.GetProperty("allowed").GetBoolean());

        var explain = await Json(await _reader.PostAsJsonAsync("/explain", body));
        Assert.Contains("student:s1#tutor@user:tess", explain.GetProperty("reason").GetRawText(), StringComparison.Ordinal);

        var first = await Json(await _reader.GetAsync($"/subjects?permission=view_attendance&resource=student:s1&limit=1&atLeast={token}"));
        Assert.Equal((2, "user:pat"), (first.GetProperty("total").GetInt32(), first.GetProperty("next").GetString()));
        var second = await Json(await _reader.GetAsync($"/subjects?permission=view_attendance&resource=student:s1&limit=1&after=user:pat&atLeast={token}"));
        Assert.Equal("user:tess", second.GetProperty("items")[0].GetString());

        var resources = await Json(await _reader.GetAsync($"/resources?subject=user:tess&permission=view_profile&type=student&atLeast={token}"));
        Assert.Equal("student:s1", resources.GetProperty("items")[0].GetString());
    }

    [Fact]
    public async Task BulkCheck_KeepsTheOrderOfTheQuestions()
    {
        await Publish();
        var token = await Write("put", "student:s2#tutor@user:tess");
        var questions = new[] { "student:s1", "student:s2", "student:s3" }.Select(r => new { subject = "user:tess", permission = "view_profile", resource = r });
        var result = await Json(await _reader.PostAsJsonAsync("/check/bulk", new { questions, freshness = new { atLeast = token } }));
        Assert.Equal("[false,true,false]", result.GetProperty("allowed").GetRawText());
    }

    [Theory]
    [InlineData("nonsense", "view_profile", "student:s1", "not a valid reference")]
    [InlineData("user:a", "fly", "student:s1", "no 'fly'")]
    [InlineData("user:a", "view_profile", "spaceship:s1", "for 'spaceship'")]
    public async Task BadQuestions_Get400WithAReason(string subject, string permission, string resource, string expected)
    {
        await Publish();
        var response = await _reader.PostAsJsonAsync("/check", new { subject, permission, resource });
        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Contains(expected, (await Json(response, false)).GetProperty("detail").GetString(), StringComparison.Ordinal);
    }

    [Theory]
    [InlineData("/check", """{"subject":"user:a","resource":"student:s1"}""")]
    [InlineData("/check", """{"subject":"user:a","permission":null,"resource":"student:s1"}""")]
    [InlineData("/check/bulk", """{"questions":[]}""")]
    [InlineData("/check", "{")]
    public async Task IncompleteRequests_Get400(string path, string json)
    {
        await Publish();
        using var body = new StringContent(json, System.Text.Encoding.UTF8, "application/json");
        Assert.Equal(HttpStatusCode.BadRequest, (await _reader.PostAsync(path, body)).StatusCode);
    }

    [Fact]
    public async Task Schema_PreviewThenPublish()
    {
        await Publish();
        await Write("put", "student:s1#guardian@user:mum");
        var rules = TestStore.CollegeRules.Replace("permission export_record = self +", "permission export_record = self + guardian +", StringComparison.Ordinal);
        var preview = await Json(await _admin.PostAsJsonAsync("/schema/preview", new { rules }));
        Assert.Equal(1, preview.GetProperty("gainedBy").GetProperty("export_record").GetInt32());

        Assert.Equal(HttpStatusCode.Conflict, (await _admin.PutAsJsonAsync("/schema", new { rules })).StatusCode);
        var approvalCode = preview.GetProperty("approvalCode").GetString();
        Assert.Equal(HttpStatusCode.OK, (await _admin.PutAsJsonAsync("/schema", new { rules, approvalCode })).StatusCode);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, (await _admin.PutAsJsonAsync("/schema", new { rules = "type user {" })).StatusCode);
    }

    [Fact]
    public async Task IdempotencyKey_WorksOverHttp()
    {
        await Publish();
        async Task<string> Send()
        {
            using var request = new HttpRequestMessage(HttpMethod.Post, "/relationships")
            {
                Content = JsonContent.Create(new { changes = new[] { new { action = "create", relationship = "student:s1#tutor@user:tess" } } }),
            };
            request.Headers.Add("Idempotency-Key", "enrol-1");
            return (await Json(await _writer.SendAsync(request))).GetProperty("token").GetString()!;
        }

        Assert.Equal(await Send(), await Send());
    }

    [Fact]
    public async Task Watch_SendsPastAndLiveChanges()
    {
        var start = await Publish();
        await Write("put", "student:s1#tutor@user:tess");
        using var cancel = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        using var stream = new StreamReader(await _reader.GetStreamAsync(new Uri($"/watch?after={start}", UriKind.Relative), cancel.Token));

        Assert.Contains("student:s1#tutor@user:tess", await NextData(stream, cancel.Token), StringComparison.Ordinal);
        await Write("remove", "student:s1#tutor@user:tess");
        var live = await NextData(stream, cancel.Token);
        Assert.Contains("\"added\":[],\"removed\":[\"student:s1#tutor@user:tess\"]", live, StringComparison.Ordinal);
        Assert.Contains("admissions-sync", live, StringComparison.Ordinal);
    }

    [Fact]
    public async Task OpenApi_DescribesTheService()
    {
        var document = await Json(await _factory.CreateClient().GetAsync("/openapi/v1.json"));
        Assert.True(document.GetProperty("paths").TryGetProperty("/check", out _));
    }

    private static async Task<string> NextData(StreamReader stream, CancellationToken cancel)
    {
        while (await stream.ReadLineAsync(cancel) is { } line)
        {
            if (line.StartsWith("data:", StringComparison.Ordinal))
            {
                return System.Text.RegularExpressions.Regex.Unescape(line);
            }
        }

        throw new EndOfStreamException();
    }

    private static async Task<JsonElement> Json(HttpResponseMessage response, bool mustSucceed = true)
    {
        var text = await response.Content.ReadAsStringAsync();
        Assert.True(!mustSucceed || response.IsSuccessStatusCode, text);
        return JsonDocument.Parse(text).RootElement;
    }

    private HttpClient Client(string key)
    {
        var client = _factory.CreateClient();
        client.DefaultRequestHeaders.Add("X-Api-Key", key);
        return client;
    }

    private async Task<string> Publish() =>
        (await Json(await _admin.PutAsJsonAsync("/schema", new { rules = TestStore.CollegeRules }))).GetProperty("token").GetString()!;

    private async Task<string> Write(string action, params string[] facts) =>
        (await Json(await _writer.PostAsJsonAsync("/relationships", new { changes = facts.Select(f => new { action, relationship = f }) })))
            .GetProperty("token").GetString()!;
}
