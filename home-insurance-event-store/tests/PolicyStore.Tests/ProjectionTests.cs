using PolicyStore.Application.Queries;
using PolicyStore.Application.Seeding;
using PolicyStore.Domain;

namespace PolicyStore.Tests;

/// <summary>One simulated book shared by the projection tests (simulating is the slow part).</summary>
public sealed class SimulatedBook : IAsyncLifetime
{
    public TestDb Db { get; private set; } = null!;

    public SimulationReport Report { get; private set; } = null!;

    public async Task InitializeAsync()
    {
        Db = await TestDb.CreateAsync();
        Report = await PortfolioSimulator.RunAsync(Db.Database, 400, 7, new DateTimeOffset(2025, 1, 6, 9, 0, 0, TimeSpan.Zero));
        await Db.Engine.CatchUpAsync();
    }

    public async Task DisposeAsync() => await Db.DisposeAsync();
}

public class ProjectionTests(SimulatedBook book) : IClassFixture<SimulatedBook>
{
    [Fact]
    public void Simulation_ProducesARealisticMixIncludingRefusals()
    {
        Assert.Equal(400, book.Report.Policies);
        Assert.True(book.Report.Accepted > 900, $"only {book.Report.Accepted} accepted");
        Assert.True(book.Report.Rejected > 0, "real traffic includes refused commands");
    }

    [Fact]
    public async Task Projections_AreCaughtUpToTheHead()
    {
        var statuses = await book.Db.Engine.StatusAsync();
        Assert.All(statuses, s => Assert.Equal(0, s.Lag));
        Assert.Equal(3, statuses.Count);
    }

    [Fact]
    public async Task Summary_MatchesReplayingEveryStream()
    {
        var page = await new PolicyQueries(book.Db.Database).ListAsync(new PolicyFilter(PageSize: 200, Status: "Live"));
        Assert.NotEmpty(page.Items);
        foreach (var row in page.Items.Take(40))
        {
            var loaded = await book.Db.Service.LoadAsync(Guid.ParseExact(row.PolicyId, "N"));
            Assert.Equal(PolicyStatus.Live, loaded.State.Status);
            Assert.Equal(loaded.Version, row.Version);
            Assert.Equal(loaded.State.AnnualPremium!.Gross.Pence, row.AnnualGrossPence);
            Assert.Equal(loaded.State.Claims.Count(c => c.Status == ClaimStatus.Open), row.OpenClaims);
        }
    }

    [Fact]
    public async Task Ledger_ReconcilesToTheEventStreamsToThePenny()
    {
        var ledger = await book.Db.ScalarAsync("SELECT COALESCE(SUM(gross_pence), 0) FROM premium_transactions");
        var streams = await book.Db.ScalarAsync("SELECT COUNT(*) FROM policy_summary WHERE policy_number IS NOT NULL");
        long fromEvents = 0;
        var page = await new PolicyQueries(book.Db.Database).ListAsync(new PolicyFilter(PageSize: 200));
        var all = new List<PolicySummaryRow>(page.Items);
        for (var p = 2; (p - 1) * 200 < page.Total; p++)
        {
            all.AddRange((await new PolicyQueries(book.Db.Database).ListAsync(new PolicyFilter(Page: p, PageSize: 200))).Items);
        }

        foreach (var row in all.Where(r => r.PolicyNumber is not null))
        {
            fromEvents += (await book.Db.Service.LoadAsync(Guid.ParseExact(row.PolicyId, "N"))).State.WrittenPremium.Pence;
        }

        Assert.Equal(400, page.Total);
        Assert.True(streams > 200);
        Assert.Equal(fromEvents, ledger);
    }

    [Fact]
    public async Task Rebuild_ReproducesTheSameReports()
    {
        var queries = new PolicyQueries(book.Db.Database);
        var before = await queries.WrittenPremiumAsync();
        var claimsBefore = await queries.ClaimsByPerilAsync();
        var replayed = await book.Db.Engine.RebuildAsync("premium-ledger");
        await book.Db.Engine.RebuildAsync("claims-register");
        Assert.True(replayed > 1000);
        Assert.Equal(before, await queries.WrittenPremiumAsync());
        Assert.Equal(claimsBefore, await queries.ClaimsByPerilAsync());
        await Assert.ThrowsAsync<KeyNotFoundException>(() => book.Db.Engine.RebuildAsync("nope"));
    }

    [Fact]
    public async Task Reports_HaveRunningTotalsAndRankedAreas()
    {
        var queries = new PolicyQueries(book.Db.Database);
        var months = await queries.WrittenPremiumAsync();
        Assert.Equal(months.Sum(m => m.NetPence), months[^1].CumulativeNetPence);
        Assert.All(months, m => Assert.Equal(m.NewBusinessPence + m.RenewalPence + m.AdjustmentPence + m.CancellationPence, m.NetPence));
        Assert.All(months, m => Assert.True(m.CancellationPence <= 0));
        var areas = await queries.AreaPerformanceAsync(minimumPolicies: 5);
        Assert.Equal(1, areas[0].Rank);
        Assert.True(areas.Count > 10);
    }

    [Fact]
    public async Task Filters_AndPagingWork()
    {
        var queries = new PolicyQueries(book.Db.Database);
        var leeds = await queries.ListAsync(new PolicyFilter(PostcodeArea: "ls", PageSize: 5));
        Assert.All(leeds.Items, r => Assert.StartsWith("LS", r.Postcode, StringComparison.Ordinal));
        Assert.True(leeds.Items.Count <= 5);
        var declined = await queries.ListAsync(new PolicyFilter(Status: "Declined"));
        Assert.All(declined.Items, r => Assert.Null(r.PolicyNumber));
    }
}
