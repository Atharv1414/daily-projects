using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using Timetabling.Application;
using Timetabling.Application.Persistence;
using Timetabling.Domain;

namespace Timetabling.Tests;

public sealed class ApiTests : IClassFixture<ApiFactory>
{
    private static readonly string[] OneAbsent = ["ENG1"];
    private static readonly string[] TwoAbsent = ["ENG1", "MAT1"];
    private readonly ApiFactory _factory;

    public ApiTests(ApiFactory factory) => _factory = factory;

    [Fact]
    public async Task Requests_WithoutAKey_AreRejected()
    {
        var response = await _factory.Client(null).GetAsync(new Uri("/schools/hollinsford", UriKind.Relative));
        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
        var wrong = await _factory.Client("not-a-key").GetAsync(new Uri("/schools/hollinsford", UriKind.Relative));
        Assert.Equal(HttpStatusCode.Unauthorized, wrong.StatusCode);
    }

    [Fact]
    public async Task Staff_CanRead_ButCannotChangeData()
    {
        var staff = _factory.Client(ApiFactory.StaffKey);
        Assert.Equal(HttpStatusCode.OK, (await staff.GetAsync(new Uri("/schools/hollinsford", UriKind.Relative))).StatusCode);
        var put = await staff.PutAsJsonAsync("/schools/other", SchoolGenerator.Generate(1, 1), Json.Options);
        Assert.Equal(HttpStatusCode.Forbidden, put.StatusCode);
        var solve = await staff.PostAsJsonAsync("/schools/hollinsford/solves", new { }, Json.Options);
        Assert.Equal(HttpStatusCode.Forbidden, solve.StatusCode);
    }

    [Fact]
    public async Task InvalidData_Returns422_WithTheErrors()
    {
        var client = _factory.Client(ApiFactory.TimetablerKey);
        var bad = Tiny.Problem([Tiny.Lesson("a", "Maths", "7A", "NOBODY")]);
        var response = await client.PutAsJsonAsync("/schools/broken", bad, Json.Options);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        var body = await response.Content.ReadFromJsonAsync<JsonElement>();
        Assert.Contains("NOBODY", body.GetProperty("errors")[0].GetString(), StringComparison.Ordinal);
    }

    [Fact]
    public async Task UnknownThings_Return404_AndBadDates422()
    {
        var client = _factory.Client(ApiFactory.TimetablerKey);
        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync(new Uri("/schools/nowhere", UriKind.Relative))).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync(new Uri("/solves/nope", UriKind.Relative))).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await client.GetAsync(new Uri("/schools/hollinsford/timetables/999", UriKind.Relative))).StatusCode);
        var badDate = await client.PutAsJsonAsync("/schools/hollinsford/cover/9-12-2026", new { absent = OneAbsent }, Json.Options);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, badDate.StatusCode);
    }

    [Fact]
    public async Task EndToEnd_Solve_Publish_View_AndPlanCover()
    {
        var client = _factory.Client(ApiFactory.TimetablerKey);
        var put = await client.PutAsJsonAsync("/schools/ashby-vale", SchoolGenerator.Generate(8, 3), Json.Options);
        Assert.Equal(HttpStatusCode.Created, put.StatusCode);

        var accepted = await client.PostAsJsonAsync("/schools/ashby-vale/solves", new { seed = 8 }, Json.Options);
        Assert.Equal(HttpStatusCode.Accepted, accepted.StatusCode);
        var job = await accepted.Content.ReadFromJsonAsync<SolveJob>(Json.Options);
        Assert.Equal($"/solves/{job!.Id}", accepted.Headers.Location!.ToString());
        var done = await ApiFactory.WaitForAsync(client, job.Id);
        Assert.Equal("succeeded", done.Status);
        var version = done.TimetableVersion!.Value;

        var check = await client.GetFromJsonAsync<JsonElement>($"/schools/ashby-vale/timetables/{version}/check");
        Assert.Equal(0, check.GetProperty("violations").GetArrayLength());
        var publish = await client.PostAsync(new Uri($"/schools/ashby-vale/timetables/{version}/publish", UriKind.Relative), null);
        Assert.Equal(HttpStatusCode.OK, publish.StatusCode);

        var staff = _factory.Client(ApiFactory.StaffKey);
        var week = await staff.GetFromJsonAsync<List<TimetableCell>>($"/schools/ashby-vale/timetables/{version}/groups/7A", Json.Options);
        Assert.Equal(30, week!.Count); // every period of the week is taught
        Assert.Equal(Enumerable.Range(0, 30), week.Select(c => c.Period));
        var teacher = await staff.GetFromJsonAsync<List<TimetableCell>>($"/schools/ashby-vale/timetables/{version}/teachers/ENG1", Json.Options);
        Assert.NotEmpty(teacher!);

        var cover = await client.PutAsJsonAsync("/schools/ashby-vale/cover/2026-12-09", new { absent = TwoAbsent }, Json.Options);
        Assert.Equal(HttpStatusCode.OK, cover.StatusCode);
        var plan = await cover.Content.ReadFromJsonAsync<JsonElement>();
        Assert.Equal(version, plan.GetProperty("timetableVersion").GetInt32());
        var assignments = plan.GetProperty("assignments").EnumerateArray().ToList();
        Assert.NotEmpty(assignments);
        Assert.All(assignments, a => Assert.NotEqual(JsonValueKind.Undefined, a.GetProperty("kind").ValueKind));
    }

    [Fact]
    public async Task RepeatedIdempotencyKey_Returns200_WithTheSameJob()
    {
        var client = _factory.Client(ApiFactory.TimetablerKey);
        using var first = new HttpRequestMessage(HttpMethod.Post, "/schools/hollinsford/solves") { Content = JsonContent.Create(new { iterations = 1000 }) };
        first.Headers.Add("Idempotency-Key", "retry-safe-1");
        using var second = new HttpRequestMessage(HttpMethod.Post, "/schools/hollinsford/solves") { Content = JsonContent.Create(new { iterations = 1000 }) };
        second.Headers.Add("Idempotency-Key", "retry-safe-1");
        var a = await client.SendAsync(first);
        var b = await client.SendAsync(second);
        Assert.Equal(HttpStatusCode.Accepted, a.StatusCode);
        Assert.Equal(HttpStatusCode.OK, b.StatusCode);
        Assert.Equal((await a.Content.ReadFromJsonAsync<SolveJob>(Json.Options))!.Id, (await b.Content.ReadFromJsonAsync<SolveJob>(Json.Options))!.Id);
    }

    [Fact]
    public async Task TooManyIterations_IsRejected()
    {
        var client = _factory.Client(ApiFactory.TimetablerKey);
        var response = await client.PostAsJsonAsync("/schools/hollinsford/solves", new { iterations = 999_999_999 }, Json.Options);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
    }

    [Fact]
    public async Task OpenApi_AndHealth_AreServed()
    {
        var client = _factory.Client(null);
        Assert.Equal(HttpStatusCode.OK, (await client.GetAsync(new Uri("/health", UriKind.Relative))).StatusCode);
        var doc = await client.GetStringAsync(new Uri("/openapi/v1.json", UriKind.Relative));
        Assert.Contains("/schools/{schoolId}/solves", doc, StringComparison.Ordinal);
    }
}
