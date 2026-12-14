using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace WardWatch.Tests;

public sealed class ApiTests : IDisposable
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Converters = { new JsonStringEnumConverter() } };
    private readonly ApiFactory _api = new();

    public void Dispose() => _api.Dispose();

    private static object Set(string id, DateTimeOffset at, int rr = 16, int spo2 = 97, bool o2 = false, int sbp = 125, int pulse = 72, string avpu = "Alert", decimal temp = 36.8m) =>
        new { messageId = id, takenAt = at, respirationRate = rr, spo2, onOxygen = o2, systolicBp = sbp, pulse, consciousness = avpu, temperature = temp };

    private async Task AdmitAsync(string id = "P1", string bed = "B1")
    {
        var r = await _api.As(Keys.NurseInCharge).PostAsJsonAsync("/patients", new { patientId = id, ward = "AMU", bed, initials = "AB", scale = "Scale1" }, Json);
        Assert.Equal(HttpStatusCode.Created, r.StatusCode);
    }

    [Fact]
    public async Task NoKey_Is401_WrongRole_Is403()
    {
        Assert.Equal(HttpStatusCode.Unauthorized, (await _api.CreateClient().GetAsync("/wards/AMU/board")).StatusCode);
        var r = await _api.As(Keys.Viewer).PostAsJsonAsync("/patients/P1/observations", Set("m1", TestDb.T0), Json);
        Assert.Equal(HttpStatusCode.Forbidden, r.StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await _api.As(Keys.Nurse).PostAsJsonAsync("/patients", new { patientId = "P1", ward = "AMU", bed = "B1", initials = "AB" }, Json)).StatusCode);
    }

    [Fact]
    public async Task ManualSet_FullJourney_RaiseAcknowledgeResolve()
    {
        await AdmitAsync();
        var nurse = _api.As(Keys.Nurse);
        var r = await nurse.PostAsJsonAsync("/patients/P1/observations", Set("m1", TestDb.T0, rr: 26, spo2: 91, o2: true, sbp: 95, pulse: 125, temp: 38.5m), Json);
        Assert.Equal(HttpStatusCode.Created, r.StatusCode);

        var board = await _api.As(Keys.Viewer).GetFromJsonAsync<JsonElement>("/wards/AMU/board", Json);
        var alert = board[0].GetProperty("alerts")[0];
        Assert.Equal("High", alert.GetProperty("risk").GetString());
        Assert.Equal("Outreach", alert.GetProperty("tier").GetString());
        var id = alert.GetProperty("id").GetInt64();

        Assert.Equal(HttpStatusCode.Forbidden, (await nurse.PostAsync($"/alerts/{id}/acknowledge", null)).StatusCode);
        var outreach = _api.As(Keys.Outreach);
        Assert.Equal(HttpStatusCode.OK, (await outreach.PostAsync($"/alerts/{id}/acknowledge", null)).StatusCode);
        Assert.Equal(HttpStatusCode.Conflict, (await outreach.PostAsync($"/alerts/{id}/acknowledge", null)).StatusCode);
        var resolved = await outreach.PostAsJsonAsync($"/alerts/{id}/resolve", new { note = "Seen by CCOT: fluids, cultures, abx; transfer to HDU" }, Json);
        Assert.Equal(HttpStatusCode.OK, resolved.StatusCode);

        var history = await _api.As(Keys.Viewer).GetFromJsonAsync<JsonElement>($"/alerts/{id}/history", Json);
        Assert.Equal(3, history.GetArrayLength());
    }

    [Fact]
    public async Task ImplausibleSet_Is422_WithReasons()
    {
        await AdmitAsync();
        var r = await _api.As(Keys.Nurse).PostAsJsonAsync("/patients/P1/observations", Set("m1", TestDb.T0, spo2: 140), Json);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, r.StatusCode);
        Assert.Contains("spo2", await r.Content.ReadAsStringAsync(), StringComparison.Ordinal);
    }

    [Fact]
    public async Task Resend_IsOk_ConflictingResend_Is409_UnknownPatient_Is404()
    {
        await AdmitAsync();
        var nurse = _api.As(Keys.Nurse);
        Assert.Equal(HttpStatusCode.Created, (await nurse.PostAsJsonAsync("/patients/P1/observations", Set("m1", TestDb.T0), Json)).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await nurse.PostAsJsonAsync("/patients/P1/observations", Set("m1", TestDb.T0), Json)).StatusCode);
        Assert.Equal(HttpStatusCode.Conflict, (await nurse.PostAsJsonAsync("/patients/P1/observations", Set("m1", TestDb.T0, pulse: 140), Json)).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await nurse.PostAsJsonAsync("/patients/P9/observations", Set("m9", TestDb.T0), Json)).StatusCode);
    }

    [Fact]
    public async Task DeviceBatch_IsQueued_ThenScored()
    {
        await AdmitAsync();
        await AdmitAsync("P2", "B2");
        var device = _api.As(Keys.Monitor);
        var batch = new
        {
            observations = new object[]
            {
                new { patientId = "P1", set = Set("d1", TestDb.T0) },
                new { patientId = "P2", set = Set("d2", TestDb.T0, rr: 24) },
                new { patientId = "P2", set = Set("d3", TestDb.T0, spo2: 20) },
            },
        };
        var r = await device.PostAsJsonAsync("/ingest/observations", batch, Json);
        Assert.Equal(HttpStatusCode.Accepted, r.StatusCode);
        var id = (await r.Content.ReadFromJsonAsync<JsonElement>(Json)).GetProperty("id").GetGuid();

        JsonElement status = default;
        for (var i = 0; i < 50; i++)
        {
            status = await device.GetFromJsonAsync<JsonElement>($"/ingest/{id}", Json);
            if (status.GetProperty("state").GetString() == "Done")
            {
                break;
            }

            await Task.Delay(50);
        }

        var outcomes = status.GetProperty("outcomes").EnumerateArray().Select(o => o.GetProperty("status").GetString()).ToList();
        Assert.Equal(["Accepted", "Accepted", "Rejected"], outcomes);
    }

    [Fact]
    public async Task ScoreCalculator_NeedsNoPatient()
    {
        var r = await _api.As(Keys.Viewer).PostAsJsonAsync("/news2/score", new { vitals = new { respirationRate = 26, spo2 = 92, onOxygen = false, systolicBp = 95, pulse = 125, consciousness = "Alert", temperature = 39.2m }, scale = "Scale1" }, Json);
        var body = await r.Content.ReadFromJsonAsync<JsonElement>(Json);
        Assert.Equal(11, body.GetProperty("total").GetInt32());
        Assert.Equal("High", body.GetProperty("risk").GetString());
    }

    [Fact]
    public async Task EventStream_PushesAlertsForTheWard()
    {
        await AdmitAsync();
        using var cts = new CancellationTokenSource(TimeSpan.FromSeconds(10));
        var viewer = _api.As(Keys.Viewer);
        using var response = await viewer.GetAsync("/wards/AMU/events", HttpCompletionOption.ResponseHeadersRead, cts.Token);
        Assert.Equal("text/event-stream", response.Content.Headers.ContentType?.MediaType);
        using var reader = new StreamReader(await response.Content.ReadAsStreamAsync(cts.Token));
        Assert.Equal("event: connected", await reader.ReadLineAsync(cts.Token));

        await _api.As(Keys.Nurse).PostAsJsonAsync("/patients/P1/observations", Set("m1", TestDb.T0, avpu: "NewConfusion"), Json);
        var lines = new List<string>();
        while (!lines.Any(l => l.Contains("SingleParameter", StringComparison.Ordinal)) && lines.Count < 40)
        {
            var line = await reader.ReadLineAsync(cts.Token);
            if (line is null)
            {
                break;
            }

            lines.Add(line);
        }

        Assert.Contains("event: observation", lines);
        Assert.Contains("event: alert", lines);
        Assert.Contains(lines, l => l.Contains("SingleParameter", StringComparison.Ordinal));
    }

    [Fact]
    public async Task Scale2_ByNurseIsForbidden_ByDoctorRescores()
    {
        await AdmitAsync();
        await _api.As(Keys.Nurse).PostAsJsonAsync("/patients/P1/observations", Set("m1", TestDb.T0, rr: 19, spo2: 90, o2: true), Json);
        Assert.Equal(HttpStatusCode.Forbidden, (await _api.As(Keys.NurseInCharge).PutAsJsonAsync("/patients/P1/spo2-scale", new { scale = "Scale2" }, Json)).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await _api.As(Keys.Doctor).PutAsJsonAsync("/patients/P1/spo2-scale", new { scale = "Scale2" }, Json)).StatusCode);

        var board = await _api.As(Keys.Viewer).GetFromJsonAsync<JsonElement>("/wards/AMU/board", Json);
        Assert.Equal(2, board[0].GetProperty("score").GetInt32());
    }
}
