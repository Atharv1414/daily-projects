using System.Net;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization;

namespace SmartCharging.Tests;

public sealed class ApiTests : IDisposable
{
    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Converters = { new JsonStringEnumConverter() } };
    private readonly ApiFactory _factory = new();

    public void Dispose() => _factory.DisposeAsync().AsTask().GetAwaiter().GetResult();

    private static object Plug(string id, string charger = "F03") => new
    {
        sessionId = id,
        chargerId = charger,
        vehicleRef = "CB72 VAN",
        priority = "Fleet",
        departsAt = Times.Afternoon.AddHours(15),
        requestedKwh = 45.0,
        vehicleMaxKw = 22.0,
    };

    [Fact]
    public async Task Requests_WithoutAKey_Are401_AndWrongRoleIs403()
    {
        Assert.Equal(HttpStatusCode.Unauthorized, (await _factory.Client(null).GetAsync("/sites/calderbrook")).StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await _factory.Client("not-a-key").GetAsync("/sites/calderbrook")).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await _factory.Client(ApiFactory.Viewer).PostAsync("/sites/calderbrook/plans", null)).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await _factory.Client(ApiFactory.ChargePoint).PostAsync("/sites/calderbrook/plans", null)).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await _factory.Client(ApiFactory.Viewer).GetAsync("/sites/calderbrook")).StatusCode);
    }

    [Fact]
    public async Task ChargingSession_EndToEnd_PlugPlanSetpointMeterStop()
    {
        var cp = _factory.Client(ApiFactory.ChargePoint);
        var op = _factory.Client(ApiFactory.Operator);

        var created = await cp.PostAsJsonAsync("/sessions", Plug("api-1"), Json);
        Assert.Equal(HttpStatusCode.Created, created.StatusCode);

        var plan = await op.PostAsync("/sites/calderbrook/plans?strategy=optimal", null);
        Assert.Equal(HttpStatusCode.Created, plan.StatusCode);
        var body = JsonNode.Parse(await plan.Content.ReadAsStringAsync())!;
        Assert.Equal(45.0, body["report"]!["deliveredKwh"]!.GetValue<double>(), 1);
        var periods = body["profiles"]![0]!["periods"]!.AsArray();
        Assert.Equal(45.0, periods.Sum(p => p!["limitKw"]!.GetValue<double>() * 0.5), 1);

        var setpoint = JsonNode.Parse(await cp.GetStringAsync("/chargers/F03/setpoint"))!;
        Assert.Equal("api-1", setpoint["sessionId"]!.GetValue<string>());

        var meter = await cp.PostAsJsonAsync("/sessions/api-1/meter-values", new { messageId = "mv-1", readAt = Times.Afternoon, energyKwh = 3.5 }, Json);
        Assert.Equal(HttpStatusCode.OK, meter.StatusCode);
        var again = JsonNode.Parse(await (await cp.PostAsJsonAsync("/sessions/api-1/meter-values", new { messageId = "mv-1", readAt = Times.Afternoon, energyKwh = 3.5 }, Json)).Content.ReadAsStringAsync())!;
        Assert.True(again["duplicate"]!.GetValue<bool>());

        var stopped = JsonNode.Parse(await (await cp.PostAsync("/sessions/api-1/stop", null)).Content.ReadAsStringAsync())!;
        Assert.Equal("completed", stopped["status"]!.GetValue<string>());
        Assert.Equal(3.5, stopped["deliveredKwh"]!.GetValue<double>());
    }

    [Fact]
    public async Task FlexEvent_PlanStaysUnderTheDnoCap()
    {
        var cp = _factory.Client(ApiFactory.ChargePoint);
        var op = _factory.Client(ApiFactory.Operator);
        for (var i = 1; i <= 8; i++)
        {
            await cp.PostAsJsonAsync("/sessions", Plug($"f-{i}", $"F{i:D2}"), Json);
        }

        var flex = await op.PostAsJsonAsync("/sites/calderbrook/flex-events", new { id = "dno-7", from = Times.Afternoon.AddMinutes(-10), to = Times.Afternoon.AddHours(4), importCapKw = 100, poundsPerMwh = 600 }, Json);
        Assert.Equal(HttpStatusCode.Created, flex.StatusCode);

        var plan = JsonNode.Parse(await (await op.PostAsync("/sites/calderbrook/plans", null)).Content.ReadAsStringAsync())!;
        var perSlot = plan["profiles"]!.AsArray()
            .SelectMany(p => p!["periods"]!.AsArray())
            .GroupBy(p => p!["slot"]!.GetValue<int>())
            .ToDictionary(g => g.Key, g => g.Sum(p => p!["limitKw"]!.GetValue<double>()));
        for (var slot = 0; slot < 8; slot++)
        {
            Assert.True(perSlot.GetValueOrDefault(slot) <= 100, $"slot {slot}: {perSlot.GetValueOrDefault(slot)} kW");
        }
    }

    [Fact]
    public async Task Errors_AreProblemDetails()
    {
        var op = _factory.Client(ApiFactory.Operator);
        var missing = await op.GetAsync("/sites/nowhere");
        Assert.Equal(HttpStatusCode.NotFound, missing.StatusCode);
        Assert.Equal("application/problem+json", missing.Content.Headers.ContentType?.MediaType);

        Assert.Equal(HttpStatusCode.UnprocessableEntity, (await op.PostAsync("/sites/calderbrook/plans?strategy=vibes", null)).StatusCode);

        var bad = await op.PostAsJsonAsync("/sessions", new { chargerId = "F01", vehicleRef = "X", priority = "Fleet", departsAt = Times.Afternoon.AddHours(-1), requestedKwh = 10, vehicleMaxKw = 11 }, Json);
        Assert.Equal(HttpStatusCode.UnprocessableEntity, bad.StatusCode);
        Assert.Contains("departsAt", await bad.Content.ReadAsStringAsync(), StringComparison.Ordinal);
    }

    [Fact]
    public async Task BackgroundReplanner_PublishesAPlanAfterAPlugIn()
    {
        var cp = _factory.Client(ApiFactory.ChargePoint);
        await cp.PostAsJsonAsync("/sessions", Plug("bg-1"), Json);
        var viewer = _factory.Client(ApiFactory.Viewer);
        HttpResponseMessage? latest = null;
        for (var i = 0; i < 50; i++)
        {
            latest = await viewer.GetAsync("/sites/calderbrook/plans/latest");
            if (latest.StatusCode == HttpStatusCode.OK)
            {
                break;
            }

            await Task.Delay(50);
        }

        Assert.Equal(HttpStatusCode.OK, latest!.StatusCode);
    }

    [Fact]
    public async Task OpenApiAndHealth_AreServed()
    {
        var anon = _factory.Client(null);
        Assert.Equal(HttpStatusCode.OK, (await anon.GetAsync("/health")).StatusCode);
        Assert.Contains("/chargers/{chargerId}/setpoint", await anon.GetStringAsync("/openapi/v1.json"), StringComparison.Ordinal);
    }
}
