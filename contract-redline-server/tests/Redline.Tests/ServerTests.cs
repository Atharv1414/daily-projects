using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http.Connections;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.AspNetCore.SignalR;
using Microsoft.AspNetCore.SignalR.Client;
using Microsoft.Data.Sqlite;
using Microsoft.Extensions.DependencyInjection;
using Redline.Core.Crdt;
using Redline.Core.Review;
using Redline.Server.Matters;

namespace Redline.Tests;

/// <summary>A real server over a temporary database file. Restarting it keeps the file.</summary>
public sealed class ServerFixture : IDisposable
{
    public static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Converters = { new JsonStringEnumConverter() } };

    private readonly string _path = Path.Combine(Path.GetTempPath(), $"redline-{Guid.NewGuid():N}.db");
    private WebApplicationFactory<Program> _factory;

    public ServerFixture() => _factory = Start();

    public string ConnectionString => $"Data Source={_path};Pooling=False";

    public IServiceProvider Services => _factory.Services;

    public HttpMessageHandler Handler => _factory.Server.CreateHandler();

    public void Restart()
    {
        _factory.Dispose();
        _factory = Start();
    }

    public HttpClient Anonymous() => _factory.CreateClient();

    public async Task<HttpClient> As(string user)
    {
        var client = _factory.CreateClient();
        client.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("Bearer", await TokenFor(user));
        return client;
    }

    public async Task<string> TokenFor(string user)
    {
        using var client = _factory.CreateClient();
        var response = await client.PostAsJsonAsync("/dev/token", new { user });
        return (await response.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("token").GetString()!;
    }

    private WebApplicationFactory<Program> Start() => new WebApplicationFactory<Program>().WithWebHostBuilder(b =>
    {
        b.UseEnvironment("Development");
        b.UseSetting("Redline:DatabasePath", _path);
    });

    public void Dispose()
    {
        _factory.Dispose();
        SqliteConnection.ClearAllPools();
        foreach (var suffix in new[] { "", "-wal", "-shm" })
        {
            File.Delete(_path + suffix);
        }
    }
}

public sealed class ServerTests(ServerFixture server) : IClassFixture<ServerFixture>
{
    private const string Draft = "1. The Goods are delivered within 30 days.\n2. Payment follows clause 1.";

    private async Task<string> NewMatter()
    {
        using var amira = await server.As("amira");
        var response = await amira.PostAsJsonAsync("/matters", new
        {
            title = "Supply of widgets",
            draft = Draft,
            participants = new[]
            {
                new { user = "amira", party = "Buyer", role = "Approver" },
                new { user = "dev", party = "Buyer", role = "Drafter" },
                new { user = "sol", party = "Seller", role = "Approver" },
                new { user = "vic", party = "Seller", role = "Viewer" },
            },
        });
        Assert.Equal(HttpStatusCode.Created, response.StatusCode);
        return (await response.Content.ReadFromJsonAsync<JsonElement>()).GetProperty("id").GetString()!;
    }

    private static async Task<DraftSession> Join(HttpClient client, string matter, string device = "laptop")
    {
        var response = await client.PostAsJsonAsync($"/matters/{matter}/join", new { device });
        response.EnsureSuccessStatusCode();
        var joined = (await response.Content.ReadFromJsonAsync<JoinResult>(ServerFixture.Json))!;
        return new DraftSession(joined.Replica, joined.Party, joined.Ops);
    }

    private static async Task<(HttpStatusCode Status, SubmitResult Result)> Send(HttpClient client, string matter, IEnumerable<Op> ops)
    {
        var response = await client.PostAsJsonAsync($"/matters/{matter}/ops", ops.ToList(), ServerFixture.Json);
        return (response.StatusCode, (await response.Content.ReadFromJsonAsync<SubmitResult>(ServerFixture.Json))!);
    }

    [Fact]
    public async Task A_change_is_proposed_accepted_and_agreed()
    {
        var matter = await NewMatter();
        using var amira = await server.As("amira");
        using var sol = await server.As("sol");
        var session = await Join(amira, matter);
        var change = session.Replace(Draft.IndexOf("30", StringComparison.Ordinal), 2, "14");
        Assert.Equal(HttpStatusCode.OK, (await Send(amira, matter, session.Outbox)).Status);

        Assert.Contains("within [-30-][+14+] days", await sol.GetStringAsync($"/matters/{matter}/text"), StringComparison.Ordinal);
        var summary = Assert.Single((await sol.GetFromJsonAsync<List<ChangeSummary>>($"/matters/{matter}/changes?status=Pending", ServerFixture.Json))!);
        var decided = await sol.PostAsJsonAsync($"/matters/{matter}/changes/{change}/decision", new { verdict = "Accept", through = summary.LastCounter });
        Assert.Equal(HttpStatusCode.OK, decided.StatusCode);
        Assert.Equal(Draft.Replace("30", "14", StringComparison.Ordinal), await amira.GetStringAsync($"/matters/{matter}/text?view=agreed"));
    }

    [Fact]
    public async Task Sending_a_batch_twice_stores_it_once_and_changed_content_is_refused()
    {
        var matter = await NewMatter();
        using var amira = await server.As("amira");
        var session = await Join(amira, matter);
        session.Insert(0, "Draft. ");
        Assert.Equal(1, (await Send(amira, matter, session.Outbox)).Result.Stored);
        var again = await Send(amira, matter, session.Outbox);
        Assert.Equal((HttpStatusCode.OK, 0, 7L), (again.Status, again.Result.Stored, again.Result.ConfirmedThrough));

        var forged = (InsertOp)session.Outbox[0] with { Text = "Final! " };
        var refused = await Send(amira, matter, [forged]);
        Assert.Equal(RefusalReason.Conflict, refused.Result.Refusal!.Reason);
    }

    [Fact]
    public async Task A_refused_operation_keeps_the_ones_before_it()
    {
        var matter = await NewMatter();
        using var dev = await server.As("dev");
        using var sol = await server.As("sol");
        var theirs = await Join(sol, matter);
        var change = theirs.Insert(0, "Draft. ");
        await Send(sol, matter, theirs.Outbox);

        var session = await Join(dev, matter);
        session.Insert(0, "New ");
        session.Accept(change);
        var (status, result) = await Send(dev, matter, session.Outbox);
        Assert.Equal(HttpStatusCode.Conflict, status);
        Assert.Equal((1, 4L, RefusalReason.NotAllowed), (result.Stored, result.ConfirmedThrough, result.Refusal!.Reason));
    }

    [Fact]
    public async Task Access_is_checked_per_contract()
    {
        var matter = await NewMatter();
        using var nobody = server.Anonymous();
        using var mallory = await server.As("mallory");
        using var vic = await server.As("vic");
        using var sol = await server.As("sol");
        Assert.Equal(HttpStatusCode.Unauthorized, (await nobody.GetAsync($"/matters/{matter}")).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await mallory.GetAsync($"/matters/{matter}/text")).StatusCode);
        Assert.Equal("[]", await mallory.GetStringAsync("/matters"));

        var viewer = await Join(vic, matter);
        viewer.Insert(0, "x");
        Assert.Equal(RefusalReason.NotAllowed, (await Send(vic, matter, viewer.Outbox)).Result.Refusal!.Reason);

        // Sol cannot write under Vic's replica number.
        Assert.Equal(HttpStatusCode.Forbidden, (await sol.PostAsJsonAsync($"/matters/{matter}/ops", viewer.Outbox, ServerFixture.Json)).StatusCode);
        Assert.Equal(HttpStatusCode.Forbidden, (await vic.PostAsJsonAsync($"/matters/{matter}/versions", new { label = "v1" })).StatusCode);
    }

    [Theory]
    [InlineData("", "text", "Approver")]
    [InlineData("Title", "", "Approver")]
    [InlineData("Title", "text", "Viewer")]
    public async Task Creating_a_contract_needs_a_title_text_and_two_approving_sides(string title, string draft, string otherRole)
    {
        using var amira = await server.As("amira");
        var response = await amira.PostAsJsonAsync("/matters", new
        {
            title,
            draft,
            participants = new[] { new { user = "amira", party = "Buyer", role = "Approver" }, new { user = "sol", party = "Seller", role = otherRole } },
        });
        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
    }

    [Fact]
    public async Task Versions_can_be_reread_and_compared_after_a_restart()
    {
        var matter = await NewMatter();
        using (var amira = await server.As("amira"))
        using (var sol = await server.As("sol"))
        {
            await amira.PostAsJsonAsync($"/matters/{matter}/versions", new { label = "First draft" });
            var session = await Join(amira, matter);
            var change = session.Replace(Draft.IndexOf("30", StringComparison.Ordinal), 2, "14");
            await Send(amira, matter, session.Outbox);
            var decision = await sol.PostAsJsonAsync($"/matters/{matter}/changes/{change}/decision", new { verdict = "Accept", through = session.Outbox[^1].LastCounter });
            decision.EnsureSuccessStatusCode();
            await sol.PostAsJsonAsync($"/matters/{matter}/versions", new { label = "Agreed" });
        }

        server.Restart();
        using var after = await server.As("amira");
        Assert.Equal(Draft, await after.GetStringAsync($"/matters/{matter}/versions/1"));
        var parts = await after.GetFromJsonAsync<List<DiffPart>>($"/matters/{matter}/compare?from=1&to=2", ServerFixture.Json);
        Assert.Equal(["30", "14"], parts!.Where(p => p.Kind != DiffKind.Same).Select(p => p.Text));
        Assert.Equal(HttpStatusCode.NotFound, (await after.GetAsync($"/matters/{matter}/versions/9")).StatusCode);

        // The same device gets its number back and carries on from where the server is.
        Assert.Equal(1, (await Join(after, matter)).Replica);
    }

    [Fact]
    public async Task The_log_refuses_edits_and_verification_finds_one_made_behind_its_back()
    {
        var matter = await NewMatter();
        using var amira = await server.As("amira");
        var session = await Join(amira, matter);
        session.Insert(0, "Draft. ");
        session.Delete(10, 3);
        await Send(amira, matter, session.Outbox);
        Assert.Equal(new AuditReport(3, true, null), await amira.GetFromJsonAsync<AuditReport>($"/matters/{matter}/audit/verify"));

        await using var connection = new SqliteConnection(server.ConnectionString);
        await connection.OpenAsync();
        await using var command = connection.CreateCommand();
        command.CommandText = "UPDATE ops SET author = 'sol' WHERE seq = 2";
        var blocked = await Assert.ThrowsAsync<SqliteException>(() => command.ExecuteNonQueryAsync());
        Assert.Contains("append-only", blocked.Message, StringComparison.Ordinal);

        command.CommandText = "DROP TRIGGER ops_no_update";
        await command.ExecuteNonQueryAsync();
        command.CommandText = $"UPDATE ops SET author = 'sol' WHERE seq = 2 AND matter_id = '{matter}'";
        await command.ExecuteNonQueryAsync();
        var report = await amira.GetFromJsonAsync<AuditReport>($"/matters/{matter}/audit/verify");
        Assert.Equal((false, 2L), (report!.Intact, report.FirstBrokenSeq));
    }

    [Fact]
    public async Task Audit_pages_through_the_log_and_checks_warn_about_broken_references()
    {
        var matter = await NewMatter();
        using var amira = await server.As("amira");
        var session = await Join(amira, matter);
        session.Delete(0, Draft.IndexOf('\n', StringComparison.Ordinal) + 1);
        await Send(amira, matter, session.Outbox);

        var page = await amira.GetFromJsonAsync<JsonElement>($"/matters/{matter}/audit?after=1&limit=1");
        Assert.Equal("del", page.GetProperty("items")[0].GetProperty("op").GetProperty("op").GetString());
        var checks = await amira.GetFromJsonAsync<JsonElement>($"/matters/{matter}/checks");
        Assert.Equal(0, checks.GetProperty("agreed").GetArrayLength());
        Assert.Equal("BrokenReference", checks.GetProperty("introducedByOpenChanges")[0].GetProperty("kind").GetString());
    }

    [Fact]
    public async Task A_failed_write_leaves_memory_and_disk_in_step()
    {
        var matter = await NewMatter();
        using var amira = await server.As("amira");
        var session = await Join(amira, matter);
        session.Insert(0, "Draft. ");

        await using var connection = new SqliteConnection(server.ConnectionString);
        await connection.OpenAsync();
        await using var command = connection.CreateCommand();
        command.CommandText = $"CREATE TRIGGER broken BEFORE INSERT ON ops WHEN NEW.matter_id = '{matter}' BEGIN SELECT RAISE (ABORT, 'disk full'); END";
        await command.ExecuteNonQueryAsync();
        using var failed = await amira.PostAsJsonAsync($"/matters/{matter}/ops", session.Outbox, ServerFixture.Json);
        Assert.Equal(HttpStatusCode.InternalServerError, failed.StatusCode);
        command.CommandText = "DROP TRIGGER broken";
        await command.ExecuteNonQueryAsync();

        Assert.Equal(Draft, await amira.GetStringAsync($"/matters/{matter}/text"));
        Assert.Equal(1, (await Send(amira, matter, session.Outbox)).Result.Stored);
    }

    [Fact]
    public async Task Devices_joining_at_once_get_different_numbers()
    {
        var matter = await NewMatter();
        using var amira = await server.As("amira");
        var sessions = await Task.WhenAll(Enumerable.Range(0, 12).Select(i => Join(amira, matter, $"tab-{i}")));
        Assert.Equal(12, sessions.Select(s => s.Replica).Distinct().Count());
    }

    [Fact]
    public async Task Live_editors_converge_and_one_that_dropped_out_catches_up()
    {
        var matter = await NewMatter();
        await using var amira = await LiveEditor.Connect(server, matter, "amira");
        await using var sol = await LiveEditor.Connect(server, matter, "sol");

        await Task.WhenAll(amira.Type("Between the Buyer and the Seller. "), sol.Type("DRAFT ONLY. "));
        await sol.Disconnect();
        await amira.Type("Version of 16 December. ");
        sol.TypeOffline("Subject to contract. ");
        await sol.Reconnect();

        using var http = await server.As("amira");
        var fingerprint = (await http.GetFromJsonAsync<JsonElement>($"/matters/{matter}")).GetProperty("fingerprint").GetString()!;
        await amira.Reaches(fingerprint);
        await sol.Reaches(fingerprint);
        var text = await amira.Text();
        Assert.Contains("Subject to contract. ", text, StringComparison.Ordinal);
        Assert.Contains("Version of 16 December. ", text, StringComparison.Ordinal);
    }

    [Fact]
    public async Task Strangers_cannot_join_a_live_contract()
    {
        var matter = await NewMatter();
        var error = await Assert.ThrowsAsync<HubException>(() => LiveEditor.Connect(server, matter, "mallory"));
        Assert.Contains("There is no contract", error.Message, StringComparison.Ordinal);
    }

    /// <summary>A minimal live client: one connection, one session and a lock between them.</summary>
    private sealed class LiveEditor(ServerFixture server, string matter, string user) : IAsyncDisposable
    {
        private readonly SemaphoreSlim _gate = new(1, 1);
        private readonly DraftSessionHolder _holder = new();
        private HubConnection? _connection;

        public static async Task<LiveEditor> Connect(ServerFixture server, string matter, string user)
        {
            var editor = new LiveEditor(server, matter, user);
            await editor.Reconnect();
            return editor;
        }

        public async Task Reconnect()
        {
            _connection = new HubConnectionBuilder()
                .WithUrl("http://localhost/hubs/negotiation", o =>
                {
                    o.HttpMessageHandlerFactory = _ => server.Handler;
                    o.Transports = HttpTransportType.LongPolling;
                    o.AccessTokenProvider = async () => await server.TokenFor(user);
                })
                .AddJsonProtocol(o => o.PayloadSerializerOptions.Converters.Add(new JsonStringEnumConverter()))
                .Build();
            _connection.On<string, List<Op>>(NegotiationHub.OpsMessage, async (_, ops) =>
            {
                await _gate.WaitAsync();
                _holder.Receive(ops);
                _gate.Release();
            });
            await _connection.StartAsync();
            var joined = await _connection.InvokeAsync<JoinResult>("Join", matter, "desk", _holder.Seen);
            await _gate.WaitAsync();
            _holder.Joined(joined);
            _gate.Release();
            await Send();
        }

        public async Task Type(string text)
        {
            foreach (var letter in text)
            {
                await _gate.WaitAsync();
                _holder.TypeNext(letter.ToString());
                _gate.Release();
                await Send();
            }
        }

        public void TypeOffline(string text) => _holder.TypeNext(text);

        public async Task Disconnect() => await _connection!.StopAsync();

        public async Task<string> Text()
        {
            await _gate.WaitAsync();
            var text = _holder.Session!.Document.ScreenText();
            _gate.Release();
            return text;
        }

        public async Task Reaches(string fingerprint)
        {
            for (var i = 0; i < 200; i++)
            {
                await _gate.WaitAsync();
                var current = _holder.Session!.Document.Fingerprint();
                _gate.Release();
                if (current == fingerprint)
                {
                    return;
                }

                await Task.Delay(50);
            }

            Assert.Fail($"{user} never caught up.");
        }

        public async ValueTask DisposeAsync()
        {
            if (_connection is not null)
            {
                await _connection.DisposeAsync();
            }

            _gate.Dispose();
        }

        private async Task Send()
        {
            await _gate.WaitAsync();
            var outbox = _holder.Session!.Outbox.ToList();
            _gate.Release();
            if (outbox.Count == 0)
            {
                return;
            }

            var result = await _connection!.InvokeAsync<SubmitResult>("Submit", matter, outbox);
            Assert.Null(result.Refusal);
            await _gate.WaitAsync();
            _holder.Session.Confirm(result.ConfirmedThrough);
            _gate.Release();
        }
    }

    /// <summary>Holds messages that arrive before the join answer, and types after the last own word.</summary>
    private sealed class DraftSessionHolder
    {
        private readonly List<Op> _early = [];

        public DraftSession? Session { get; private set; }

        public Dictionary<int, long> Seen => Session?.Document.Version.Entries.ToDictionary() ?? [];

        public void Receive(List<Op> ops)
        {
            if (Session is null)
            {
                _early.AddRange(ops);
            }
            else
            {
                Session.Receive(ops);
            }
        }

        public void Joined(JoinResult joined)
        {
            Session ??= new DraftSession(joined.Replica, joined.Party);
            Session.Receive(joined.Ops.Concat(_early));
        }

        public void TypeNext(string text)
        {
            var own = new OpId(Session!.Replica, Session.Document.Version[Session.Replica]);
            Session.Insert(Session.Document.HasCharacter(own) ? Session.Document.PositionOf(own) + 1 : 0, text);
        }
    }
}

public sealed class StartupTests
{
    [Fact]
    public async Task Outside_development_a_signing_key_is_required_and_the_token_endpoint_is_gone()
    {
        var path = Path.Combine(Path.GetTempPath(), $"redline-{Guid.NewGuid():N}.db");
        await using var weak = new WebApplicationFactory<Program>().WithWebHostBuilder(b =>
            b.UseEnvironment("Production").UseSetting("Redline:DatabasePath", path).UseSetting("Redline:SigningKey", "short"));
        Assert.Throws<InvalidOperationException>(() => weak.Services);

        await using var strong = new WebApplicationFactory<Program>().WithWebHostBuilder(b =>
            b.UseEnvironment("Production").UseSetting("Redline:DatabasePath", path).UseSetting("Redline:SigningKey", new string('k', 32)));
        using var client = strong.CreateClient();
        Assert.Equal(HttpStatusCode.NotFound, (await client.PostAsJsonAsync("/dev/token", new { user = "amira" })).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await client.GetAsync("/health")).StatusCode);
        SqliteConnection.ClearAllPools();
        File.Delete(path);
    }
}
