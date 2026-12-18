using System.Globalization;
using Microsoft.Data.Sqlite;
using OrderSaga.Application;
using OrderSaga.Application.Participants;
using OrderSaga.Application.Services;
using OrderSaga.Domain;
using OrderSaga.Sim;

namespace OrderSaga.Tests;

/// <summary>A runtime over a temp-file database and a manual clock.</summary>
internal sealed class TestRuntime : IAsyncDisposable
{
    public static readonly DateTimeOffset T0 = new(2026, 12, 18, 9, 0, 0, TimeSpan.Zero);

    private TestRuntime(SagaRuntime runtime, ManualClock clock, string path)
    {
        Runtime = runtime;
        Clock = clock;
        Path = path;
    }

    public SagaRuntime Runtime { get; }

    public ManualClock Clock { get; }

    public string Path { get; }

    public static async Task<TestRuntime> CreateAsync(FaultInjector? faults = null, SagaDefinition? definition = null)
    {
        var path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"ordersaga-test-{Guid.NewGuid():N}.db");
        var clock = new ManualClock(T0);
        var options = new OrderSagaOptions { ConnectionString = $"Data Source={path};Pooling=False", LeaseSeconds = 30 };
        var runtime = await SagaRuntime.CreateAsync(options, faults ?? new FaultInjector(), clock, definition);
        return new TestRuntime(runtime, clock, path);
    }

    public static OrderRequest Basket(string postcode = "LS1 4AP", string token = "tok_ok", params OrderLineRequest[] lines) =>
        new("cust-00001", lines.Length > 0 ? lines : [new("LH-MUG-STONE", 2), new("LH-CANDLE-FIG", 1)], postcode, token);

    public async Task<Guid> PlaceAsync(OrderRequest? request = null, string? key = null) =>
        (await Runtime.Orders.PlaceAsync(key ?? Guid.NewGuid().ToString(), request ?? Basket())).Order.Id;

    /// <summary>Runs one engine, moving the clock past backoffs, until nothing is active.</summary>
    public async Task SettleAsync(string worker = "w1")
    {
        for (var i = 0; i < 2_000; i++)
        {
            if (await Runtime.Engine.RunOnceAsync(worker) == 0)
            {
                var active = (await Runtime.Store.CountsAsync()).Where(c => c.Status is SagaStatus.Running or SagaStatus.Compensating).Sum(c => c.Count);
                if (active == 0)
                {
                    return;
                }

                Clock.Advance(TimeSpan.FromSeconds(1));
            }
        }

        throw new TimeoutException("Sagas did not settle.");
    }

    public async Task<long> ScalarAsync(string sql)
    {
        await using var c = await Runtime.Database.OpenAsync();
        await using var cmd = c.CreateCommand();
        cmd.CommandText = sql;
        return Convert.ToInt64(await cmd.ExecuteScalarAsync(), CultureInfo.InvariantCulture);
    }

    public ValueTask DisposeAsync()
    {
        Runtime.Dispose();
        SqliteConnection.ClearAllPools();
        foreach (var suffix in new[] { string.Empty, "-wal", "-shm" })
        {
            File.Delete(Path + suffix);
        }

        return ValueTask.CompletedTask;
    }
}

public class EngineTests
{
    [Fact]
    public async Task HappyPath_CompletesAndRecordsTimeline()
    {
        await using var t = await TestRuntime.CreateAsync();
        var id = await t.PlaceAsync();
        await t.SettleAsync();

        var view = await t.Runtime.Orders.GetAsync(id);
        Assert.Equal("Completed", view.Status);
        Assert.StartsWith("pay_", view.PaymentId, StringComparison.Ordinal);
        Assert.StartsWith("shp_", view.ShipmentId, StringComparison.Ordinal);
        Assert.Equal("£51.95", view.Total);
        var timeline = await t.Runtime.Orders.TimelineAsync(id);
        Assert.Equal(["Start", "ReserveStock", "AuthorisePayment", "BookCourier", "CapturePayment", "CommitStock", "SendConfirmation"], timeline.Select(e => e.Action));
        Assert.True((await InvariantChecker.CheckAsync(t.Runtime.Database)).Holds);
        Assert.Equal(7_200 - 2, await t.ScalarAsync("SELECT on_hand FROM stock WHERE sku = 'LH-MUG-STONE'"));
    }

    [Fact]
    public async Task CrashAfterStep_LeaseExpires_AnotherEngineFinishesWithoutDoubleCharging()
    {
        await using var t = await TestRuntime.CreateAsync();
        var id = await t.PlaceAsync();
        var crashedOnce = false;
        t.Runtime.Engine.CrashAfterStep = (r, _) =>
        {
            if (r.State.StepIndex == 1 && !crashedOnce)
            {
                crashedOnce = true;
                return true;
            }

            return false;
        };

        await t.Runtime.Engine.RunOnceAsync("w1"); // ReserveStock
        await t.Runtime.Engine.RunOnceAsync("w1"); // AuthorisePayment applied, then "crash": no save, lease held
        Assert.Equal(1, await t.ScalarAsync("SELECT COUNT(*) FROM payments"));
        Assert.Equal(0, await t.Runtime.NewEngine().RunOnceAsync("w2")); // still leased

        t.Clock.Advance(TimeSpan.FromSeconds(31));
        var other = t.Runtime.NewEngine();
        await other.DrainAsync("w2");
        Assert.Equal("Completed", (await t.Runtime.Orders.GetAsync(id)).Status);
        Assert.Equal(1, await t.ScalarAsync("SELECT COUNT(*) FROM payments"));
        Assert.True((await InvariantChecker.CheckAsync(t.Runtime.Database)).Holds);
    }

    [Fact]
    public async Task LostReply_RetryHitsIdempotencyRecord()
    {
        var faults = new FaultInjector(seed: 1).Set("payments", new FaultProfile(LostReplyRate: 1.0));
        await using var t = await TestRuntime.CreateAsync(faults);
        var id = await t.PlaceAsync();
        await t.Runtime.Engine.RunOnceAsync("w1"); // reserve
        await t.Runtime.Engine.RunOnceAsync("w1"); // authorise: applied, reply lost
        var view = await t.Runtime.Orders.GetAsync(id);
        Assert.Equal(1, view.Attempt);
        Assert.Equal("AuthorisePayment", view.CurrentAction);

        faults.Set("payments", FaultProfile.None);
        await t.SettleAsync();
        Assert.Equal("Completed", (await t.Runtime.Orders.GetAsync(id)).Status);
        Assert.Equal(1, await t.ScalarAsync("SELECT COUNT(*) FROM payments"));
    }

    [Fact]
    public async Task Claim_IsExclusiveBetweenEngines()
    {
        await using var t = await TestRuntime.CreateAsync();
        await t.PlaceAsync();
        var first = await t.Runtime.Store.ClaimDueAsync("a", t.Clock.GetUtcNow(), TimeSpan.FromSeconds(30), 10);
        var second = await t.Runtime.Store.ClaimDueAsync("b", t.Clock.GetUtcNow(), TimeSpan.FromSeconds(30), 10);
        Assert.Single(first);
        Assert.Empty(second);
    }

    [Fact]
    public async Task Save_IsFencedOnLeaseOwner()
    {
        await using var t = await TestRuntime.CreateAsync();
        await t.PlaceAsync();
        var claimed = (await t.Runtime.Store.ClaimDueAsync("a", t.Clock.GetUtcNow(), TimeSpan.FromSeconds(30), 1))[0];
        var transition = t.Runtime.Machine.Apply(claimed.State, StepOutcome.Ok(), t.Clock.GetUtcNow());
        Assert.False(await t.Runtime.Store.SaveAsync("b", transition, 1));
        Assert.True(await t.Runtime.Store.SaveAsync("a", transition, 1));
    }

    [Fact]
    public async Task ConcurrentEngines_ProcessEverySagaExactlyOnceToTheEnd()
    {
        await using var t = await TestRuntime.CreateAsync();
        for (var i = 0; i < 60; i++)
        {
            await t.PlaceAsync();
        }

        var engines = Enumerable.Range(0, 4).Select(_ => t.Runtime.NewEngine()).ToList();
        for (var round = 0; round < 50; round++)
        {
            var work = await Task.WhenAll(engines.Select((e, i) => Task.Run(() => e.RunOnceAsync($"e{i}"))));
            if (work.Sum() == 0)
            {
                break;
            }
        }

        var counts = await t.Runtime.Store.CountsAsync();
        Assert.Equal(60, counts.Single(c => c.Status == SagaStatus.Completed).Count);
        Assert.Equal(60, await t.ScalarAsync("SELECT COUNT(*) FROM emails"));
        Assert.True((await InvariantChecker.CheckAsync(t.Runtime.Database)).Holds);
    }

    [Fact]
    public async Task Place_IsIdempotentPerKey_AndRejectsKeyReuseWithDifferentBody()
    {
        await using var t = await TestRuntime.CreateAsync();
        var a = await t.Runtime.Orders.PlaceAsync("key-1", TestRuntime.Basket());
        var b = await t.Runtime.Orders.PlaceAsync("key-1", TestRuntime.Basket());
        Assert.True(a.Created);
        Assert.False(b.Created);
        Assert.Equal(a.Order.Id, b.Order.Id);
        var e = await Assert.ThrowsAsync<OrderSagaException>(() => t.Runtime.Orders.PlaceAsync("key-1", TestRuntime.Basket(postcode: "M1 1AE")));
        Assert.Equal(ErrorKind.Conflict, e.Kind);
    }

    [Fact]
    public async Task Place_WithoutKeyOrWithBadBasket_IsValidationError()
    {
        await using var t = await TestRuntime.CreateAsync();
        await Assert.ThrowsAsync<ValidationException>(() => t.Runtime.Orders.PlaceAsync(null, TestRuntime.Basket()));
        var e = await Assert.ThrowsAsync<ValidationException>(() => t.Runtime.Orders.PlaceAsync("k", TestRuntime.Basket(lines: new OrderLineRequest("NOT-A-SKU", 1))));
        Assert.Contains("lines[NOT-A-SKU]", e.Errors.Keys);
    }

    [Fact]
    public async Task CancelBeforeCapture_ReleasesStockAndVoidsAuthorisation()
    {
        await using var t = await TestRuntime.CreateAsync();
        var id = await t.PlaceAsync();
        await t.Runtime.Engine.RunOnceAsync("w1"); // reserve
        await t.Runtime.Engine.RunOnceAsync("w1"); // authorise
        var view = await t.Runtime.Orders.CancelAsync(id);
        Assert.True(view.CancelRequested);
        await t.SettleAsync();

        Assert.Equal("Compensated", (await t.Runtime.Orders.GetAsync(id)).Status);
        Assert.Equal("Voided", await StatusAsync(t, "payments"));
        Assert.Equal(0, await t.ScalarAsync("SELECT SUM(reserved) FROM stock"));
        Assert.Equal(0, await t.ScalarAsync("SELECT COUNT(*) FROM shipments WHERE status = 'Booked'"));
    }

    [Fact]
    public async Task CancelAfterCapture_IsConflict()
    {
        await using var t = await TestRuntime.CreateAsync();
        var id = await t.PlaceAsync();
        for (var i = 0; i < 4; i++)
        {
            await t.Runtime.Engine.RunOnceAsync("w1");
        }

        var e = await Assert.ThrowsAsync<OrderSagaException>(() => t.Runtime.Orders.CancelAsync(id));
        Assert.Equal(ErrorKind.Conflict, e.Kind);
    }

    [Fact]
    public async Task OutOfStock_CompensatesWithoutTouchingStock()
    {
        await using var t = await TestRuntime.CreateAsync();
        // 18 clocks in stock: the first order of ten takes them, the second cannot be filled.
        await t.PlaceAsync(TestRuntime.Basket(lines: new OrderLineRequest("LH-CLOCK-WALL", 10)));
        await t.SettleAsync();
        var id = await t.PlaceAsync(TestRuntime.Basket(lines: new OrderLineRequest("LH-CLOCK-WALL", 10)));
        await t.SettleAsync();
        var view = await t.Runtime.Orders.GetAsync(id);
        Assert.Equal("Compensated", view.Status);
        Assert.Contains("Only 8 of LH-CLOCK-WALL available", view.FailureReason, StringComparison.Ordinal);
        Assert.Equal(1, await t.ScalarAsync("SELECT COUNT(*) FROM payments"));
        Assert.Equal(8, await t.ScalarAsync("SELECT on_hand FROM stock WHERE sku = 'LH-CLOCK-WALL'"));
    }

    [Fact]
    public async Task UnservedPostcode_UndoesAuthorisationAndReservation()
    {
        await using var t = await TestRuntime.CreateAsync();
        var id = await t.PlaceAsync(TestRuntime.Basket(postcode: "ZE1 0LS"));
        await t.SettleAsync();
        Assert.Equal("Compensated", (await t.Runtime.Orders.GetAsync(id)).Status);
        Assert.Equal("Voided", await StatusAsync(t, "payments"));
        var actions = (await t.Runtime.Orders.TimelineAsync(id)).Select(e => e.Action).ToList();
        Assert.Equal(["UndoAuthorisePayment", "UndoReserveStock"], actions.Where(a => a.StartsWith("Undo", StringComparison.Ordinal)));
    }

    [Fact]
    public async Task SlowParticipant_TimesOutAsUnknownAndRetries()
    {
        var definition = new SagaDefinition(
            [
                new(StepName.ReserveStock, StepKind.Compensatable, 3, TimeSpan.FromMilliseconds(50)),
                new(StepName.CapturePayment, StepKind.Pivot, 3, TimeSpan.FromSeconds(5)),
            ],
            3,
            BackoffPolicy.Default);
        var faults = new FaultInjector().Set("inventory", new FaultProfile(SlowRate: 1.0, SlowLatency: TimeSpan.FromSeconds(2)));
        await using var t = await TestRuntime.CreateAsync(faults, definition);
        var id = await t.PlaceAsync();
        await t.Runtime.Engine.RunOnceAsync("w1");
        var timeline = await t.Runtime.Orders.TimelineAsync(id);
        Assert.Equal("Unknown", timeline[^1].Outcome);
        Assert.Contains("timed out", timeline[^1].Detail, StringComparison.Ordinal);
    }

    [Fact]
    public async Task StuckSaga_CanBeResumedByOperatorOnce()
    {
        var faults = new FaultInjector().Set("notifications", new FaultProfile(UnavailableRate: 1.0));
        await using var t = await TestRuntime.CreateAsync(faults);
        var id = await t.PlaceAsync();
        await t.SettleAsync();
        Assert.Equal("Stuck", (await t.Runtime.Orders.GetAsync(id)).Status);

        faults.Set("notifications", FaultProfile.None);
        var resumed = await t.Runtime.Orders.ResumeAsync(id, "ops-team");
        Assert.Equal("Running", resumed.Status);
        await Assert.ThrowsAsync<OrderSagaException>(() => t.Runtime.Orders.ResumeAsync(id, "someone-else"));
        await t.SettleAsync();
        Assert.Equal("Completed", (await t.Runtime.Orders.GetAsync(id)).Status);
    }

    [Theory]
    [InlineData(11)]
    [InlineData(2026)]
    public async Task ChaosRun_KeepsEveryInvariant(int seed)
    {
        var result = await ChaosRunner.RunAsync(new ChaosSettings(Orders: 400, Workers: 3, Seed: seed, UnavailableRate: 0.15, LostReplyRate: 0.08, CrashRate: 0.03, CancelRate: 0.08));
        Assert.True(result.Invariants.Holds, string.Join("\n", result.Invariants.Violations));
        Assert.Equal(400, result.Statuses.Sum(s => s.Count));
        Assert.True(result.FaultsLostReplies > 0 && result.Metrics.SimulatedCrashes > 0);
        Assert.DoesNotContain(result.Statuses, s => s.Status is SagaStatus.Running or SagaStatus.Compensating);
    }

    private static async Task<string> StatusAsync(TestRuntime t, string table)
    {
        await using var c = await t.Runtime.Database.OpenAsync();
        await using var cmd = c.CreateCommand();
        cmd.CommandText = $"SELECT status FROM {table} LIMIT 1";
        return (string)(await cmd.ExecuteScalarAsync())!;
    }
}
