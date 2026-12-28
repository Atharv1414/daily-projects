using System.Net;
using System.Net.Http.Json;
using Quayside.Cli;
using Quayside.Gate;
using Quayside.Raft;
using Quayside.Server;

namespace Quayside.Tests;

/// <summary>Real servers over real sockets, with files on disk.</summary>
public class ServerTests
{
    private static readonly DateTimeOffset Nine = LocalCluster.Tomorrow(9);

    private static string Box(int serial) => ContainerNumber.Create("TSTU", serial);

    private static async Task<T> Body<T>(HttpResponseMessage response) =>
        (await response.Content.ReadFromJsonAsync<T>(LocalCluster.Json))!;

    [Fact]
    public async Task LeaderKilled_NothingConfirmedIsLostAndRepeatsAreHarmless()
    {
        await using LocalCluster cluster = await LocalCluster.StartAsync(snapshotEvery: 5);
        await cluster.OpenSlotAsync(Nine, 10);
        using HttpResponseMessage first = await cluster.BookAsync(Nine, Box(1), "one");
        Booking booked = await Body<Booking>(first);
        int old = await cluster.LeaderAsync();
        await cluster.KillAsync(old);

        using HttpResponseMessage again = await cluster.BookAsync(Nine, Box(1), "one");
        Assert.Equal(booked, await Body<Booking>(again));
        using HttpResponseMessage second = await cluster.BookAsync(Nine, Box(2), "two");
        Assert.Equal(HttpStatusCode.OK, second.StatusCode);

        for (int i = 0; i < 12; i++)
        {
            await cluster.OpenSlotAsync(Nine.AddHours(i + 1), i); // Far enough for the old leader to need a snapshot.
        }

        await cluster.StartAsync(old);
        ServerStatus? returned = null;
        ServerStatus? leader = null;
        for (int i = 0; i < 300 && (returned is null || returned.Digest != leader?.Digest); i++)
        {
            await Task.Delay(20);
            returned = await cluster.StatusAsync(old);
            leader = await cluster.StatusAsync(await cluster.LeaderAsync());
        }

        Assert.Equal(leader!.Digest, returned!.Digest);
    }

    [Fact]
    public async Task MajorityDown_RefusesInsteadOfGuessing()
    {
        await using LocalCluster cluster = await LocalCluster.StartAsync();
        int leader = await cluster.LeaderAsync();
        foreach (int id in cluster.Running.Where(id => id != leader).ToList())
        {
            await cluster.KillAsync(id);
        }

        using var http = new HttpClient();
        http.DefaultRequestHeaders.Add("X-Api-Key", LocalCluster.Haulier);
        Uri url = cluster.Members.First(m => m.Id == leader).Url;
        using HttpResponseMessage response = await http.GetAsync(new Uri(url, "/slots?from=2027-01-01T00:00:00Z&to=2027-01-02T00:00:00Z"));
        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
    }

    [Fact]
    public async Task Api_FullStory()
    {
        await using LocalCluster cluster = await LocalCluster.StartAsync();
        await cluster.OpenSlotAsync(Nine, 4);
        await cluster.OpenSlotAsync(Nine.AddHours(1), 4);
        int leader = await cluster.LeaderAsync();
        int follower = cluster.Running.First(id => id != leader);

        // A follower points to the leader, and the client ends up in the right place.
        using HttpResponseMessage viaFollower = await cluster.BookAsync(Nine, Box(1), "a", to: follower);
        Booking booking = await Body<Booking>(viaFollower);
        Assert.Equal("Marram Haulage", booking.Haulier);

        using HttpResponseMessage reused = await cluster.BookAsync(Nine, Box(2), "a");
        Assert.Equal(HttpStatusCode.Conflict, reused.StatusCode);
        using HttpResponseMessage badBox = await cluster.BookAsync(Nine, "TSTU0000019", "b");
        Assert.Equal(HttpStatusCode.BadRequest, badBox.StatusCode);
        using HttpResponseMessage noKey = await cluster.SendAsync(
            HttpMethod.Post, "/bookings", LocalCluster.Haulier, new BookRequest(Box(3), "AB12", Nine));
        Assert.Equal(HttpStatusCode.BadRequest, noKey.StatusCode);

        using HttpResponseMessage moved = await cluster.SendAsync(
            HttpMethod.Put, $"/bookings/{booking.Id}/slot", LocalCluster.Haulier, new MoveRequest(Nine.AddHours(1)), "c");
        Assert.Equal(Nine.AddHours(1), (await Body<Booking>(moved)).Slot);
        using HttpResponseMessage early = await cluster.SendAsync(HttpMethod.Post, $"/bookings/{booking.Id}/arrival", LocalCluster.Gate);
        Assert.Contains("too early", await early.Content.ReadAsStringAsync(), StringComparison.Ordinal);

        using HttpResponseMessage theirs = await cluster.SendAsync(
            HttpMethod.Delete, $"/bookings/{booking.Id}", LocalCluster.OtherHaulier, repeatKey: "d");
        Assert.Equal(HttpStatusCode.NotFound, theirs.StatusCode);
        using HttpResponseMessage cancelled = await cluster.SendAsync(
            HttpMethod.Delete, $"/bookings/{booking.Id}", LocalCluster.Haulier, repeatKey: "e");
        Assert.Equal(BookingStatus.Cancelled, (await Body<Booking>(cancelled)).Status);
    }

    [Fact]
    public async Task Bookings_ArePagedAndPrivate()
    {
        await using LocalCluster cluster = await LocalCluster.StartAsync(servers: 1);
        await cluster.OpenSlotAsync(Nine, 20);
        for (int i = 1; i <= 5; i++)
        {
            using HttpResponseMessage mine = await cluster.BookAsync(Nine, Box(i), $"k{i}");
        }

        using HttpResponseMessage other = await cluster.BookAsync(Nine, Box(9), "k9", LocalCluster.OtherHaulier);
        using HttpResponseMessage first = await cluster.SendAsync(HttpMethod.Get, "/bookings?limit=3", LocalCluster.Haulier);
        BookingPage page = await Body<BookingPage>(first);
        Assert.Equal((3, 3L), (page.Bookings.Count, page.Next));
        using HttpResponseMessage second = await cluster.SendAsync(HttpMethod.Get, "/bookings?limit=3&after=3", LocalCluster.Haulier);
        BookingPage last = await Body<BookingPage>(second);
        Assert.Equal([4L, 5L], last.Bookings.Select(b => b.Id));
        Assert.Null(last.Next);
        using HttpResponseMessage all = await cluster.SendAsync(HttpMethod.Get, "/bookings", LocalCluster.Gate);
        Assert.Equal(6, (await Body<BookingPage>(all)).Bookings.Count);
    }

    [Theory]
    [InlineData("nobody-knows-me", HttpStatusCode.Unauthorized)]
    [InlineData(LocalCluster.Haulier, HttpStatusCode.Forbidden)]
    [InlineData(LocalCluster.Gate, HttpStatusCode.Forbidden)]
    public async Task Capacity_IsForPlannersOnly(string key, HttpStatusCode expected)
    {
        await using LocalCluster cluster = await LocalCluster.StartAsync(servers: 1);
        using HttpResponseMessage response = await cluster.SendAsync(
            HttpMethod.Put, "/slots/2027-05-01T09:00:00Z", key, new CapacityRequest(5));
        Assert.Equal(expected, response.StatusCode);
    }

    [Fact]
    public async Task ClusterDoor_WithoutTheKey_IsClosed()
    {
        await using LocalCluster cluster = await LocalCluster.StartAsync(servers: 1);
        using var http = new HttpClient();
        using HttpResponseMessage response = await http.PostAsJsonAsync(
            new Uri(cluster.Members[0].Url, "/raft/2"), new List<Message> { new AppendRequest(99, 0, 0, [], 0, 1) });
        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
    }

    [Fact]
    public async Task PlannedRestart_HandsOverLeadership()
    {
        await using LocalCluster cluster = await LocalCluster.StartAsync();
        int leader = await cluster.LeaderAsync();
        int next = cluster.Running.First(id => id != leader);
        using HttpResponseMessage response = await cluster.SendAsync(HttpMethod.Post, $"/cluster/leader/{next}", LocalCluster.Planner);
        Assert.Equal(HttpStatusCode.Accepted, response.StatusCode);
        for (int i = 0; i < 100 && await cluster.LeaderAsync() != next; i++)
        {
            await Task.Delay(20);
        }

        Assert.Equal(next, await cluster.LeaderAsync());
    }

    [Fact]
    public void Settings_WithProblems_ListThemAll()
    {
        var settings = new ServerSettings { Id = 4, ClusterKey = "short" };
        string message = Assert.Throws<InvalidOperationException>(settings.Checked).Message;
        Assert.Contains("Gate:Id 4", message, StringComparison.Ordinal);
        Assert.Contains("16 characters", message, StringComparison.Ordinal);
    }
}
