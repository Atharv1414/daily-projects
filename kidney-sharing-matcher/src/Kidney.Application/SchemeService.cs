using System.Collections.Immutable;
using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;
using Kidney.Domain;
using Kidney.Optimiser;
using Kidney.Verification;
using Microsoft.Data.Sqlite;

namespace Kidney.Application;

/// <param name="Centre">The hospital this person works for, or null for the national team.</param>
public sealed record Actor(string Name, string? Centre)
{
    public bool IsNational => Centre is null;
}

public sealed record NewParticipant(
    string Id, string Centre, string DonorBlood, string DonorTissue, int DonorAge,
    string? PatientBlood = null, string? PatientTissue = null, string? Antibodies = null);

public sealed record ParticipantView(string Id, string Centre, string Status, int PreviousRuns, int? Sensitisation, bool Altruist);

public sealed record GiftView(string FromEntry, string FromCentre, string ToEntry, string ToCentre);

public sealed record ExchangeView(long Id, string State, int Version, int Transplants, IReadOnlyList<GiftView> Gifts);

public sealed record RunView(long Id, DateTimeOffset CreatedAt, string State, int Transplants, IReadOnlyDictionary<string, long> Goals, IReadOnlyList<ExchangeView> Exchanges);

public sealed record AuditEntry(DateTimeOffset At, string Who, string Action, string About, string Detail);

/// <summary>What went wrong with a planned exchange: someone left, or a blood sample reacted.</summary>
public sealed record FailureReport(string? Withdrawn = null, string? ReactionFrom = null, string? ReactionTo = null);

/// <summary>Everything the scheme does, from registering a pair to closing a run.</summary>
public sealed class SchemeService(Database database, TimeProvider clock)
{
    private const string Hidden = "another centre";

    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web)
    {
        Converters = { new JsonStringEnumConverter() },
        MaxDepth = 4096, // a proof with many splits nests deeply
    };

    public ParticipantView Register(NewParticipant request, Actor actor)
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentNullException.ThrowIfNull(actor);
        if (string.IsNullOrWhiteSpace(request.Id) || request.Id.Length > 40 || string.IsNullOrWhiteSpace(request.Centre))
        {
            throw new KidneyException("bad-request", "An entry needs an id of up to 40 characters and a centre.");
        }

        RequireCentre(actor, request.Centre);
        var person = ToParticipant(request);
        return database.Write(db =>
        {
            try
            {
                db.Execute(
                    """
                    INSERT INTO participant (id, centre, donor_blood, donor_tissue, donor_age, patient_blood, patient_tissue, antibodies, sensitisation)
                    VALUES ($id, $centre, $db, $dt, $da, $pb, $pt, $ab, $s)
                    """,
                    ("$id", person.Id), ("$centre", person.Centre), ("$db", person.Donor.Blood.ToString()),
                    ("$dt", person.Donor.Tissue.ToString()), ("$da", person.Donor.Age), ("$pb", person.Recipient?.Blood.ToString()),
                    ("$pt", person.Recipient?.Tissue.ToString()), ("$ab", person.Recipient?.Antibodies.ToString()),
                    ("$s", person.Recipient?.Sensitisation));
            }
            catch (SqliteException e) when (e.SqliteExtendedErrorCode is 1555 or 2067)
            {
                throw new KidneyException("duplicate-id", $"{person.Id} is already registered.");
            }

            Record(db, actor, "registered", person.Id, person.IsAltruist ? "altruistic donor" : "pair");
            return View(person, "waiting");
        });
    }

    public ParticipantView Get(string id, Actor actor) => database.Read(db =>
    {
        var (person, status) = Load(db, id);
        RequireCentre(actor, person.Centre);
        return View(person, status);
    });

    /// <summary>Takes a waiting entry out of the next run, or puts it back.</summary>
    public ParticipantView SetPaused(string id, bool paused, Actor actor) => database.Write(db =>
    {
        var (person, _) = Load(db, id);
        RequireCentre(actor, person.Centre);
        var (from, to) = paused ? ("waiting", "paused") : ("paused", "waiting");
        if (db.Execute("UPDATE participant SET status = $to WHERE id = $id AND status = $from", ("$to", to), ("$from", from), ("$id", id)) == 0)
        {
            throw new KidneyException("wrong-state", $"{id} is not {from}.");
        }

        Record(db, actor, paused ? "paused" : "resumed", id, string.Empty);
        return View(person, to);
    });

    /// <summary>
    /// Matches everyone who is waiting. The plan is saved only if the separate checker accepts its proof.
    /// </summary>
    public RunView StartRun(Actor actor, CancellationToken cancel = default)
    {
        RequireNational(actor);

        // The write lock is held while solving, so nobody can be paused or withdrawn between being read and being matched.
        return database.Write(db =>
        {
            if (db.Query("SELECT id FROM matching_run WHERE state = 'open'", r => r.GetInt64(0)) is [var open, ..])
            {
                throw new KidneyException("run-open", $"Run {open} has to be closed first.");
            }

            var people = db.Query("SELECT * FROM participant WHERE status = 'waiting'", r => Read(r).Person);
            var ruledOut = db.Query("SELECT donor_entry, patient_entry FROM ruled_out", r => (r.GetString(0), r.GetString(1)));
            var pool = new StoredPool([.. people], [.. ruledOut.Select(x => new[] { x.Item1, x.Item2 })]);
            var graph = pool.ToGraph();
            var plan = HierarchicalMatcher.Solve(graph, Policy.Uk, cancel: cancel);
            var verdict = CertificateChecker.Check(graph, plan.Certificate!);
            if (!verdict.Holds)
            {
                throw new InvalidOperationException($"The plan was not saved because its proof failed: {verdict.Problem}");
            }

            var run = db.Insert(
                "INSERT INTO matching_run (created_at, created_by, pool, certificate) VALUES ($at, $by, $pool, $cert)",
                ("$at", Now()), ("$by", actor.Name), ("$pool", JsonSerializer.Serialize(pool, Json)),
                ("$cert", JsonSerializer.Serialize(plan.Certificate, Json)));
            foreach (var exchange in plan.Exchanges)
            {
                var ring = JsonSerializer.Serialize(exchange.Members.Select(m => graph.Participants[m].Id), Json);
                db.Insert("INSERT INTO exchange (run_id, planned, current) VALUES ($run, $ring, $ring)", ("$run", run), ("$ring", ring));
                foreach (var member in exchange.Members)
                {
                    SetStatus(db, graph.Participants[member].Id, "matched");
                }
            }

            Record(db, actor, "run started", run.ToString(CultureInfo.InvariantCulture), $"{plan.Transplants} transplants planned");
            return LoadRun(db, run, actor);
        });
    }

    public RunView GetRun(long id, Actor actor) => database.Read(db => LoadRun(db, id, actor));

    public Certificate GetCertificate(long id, Actor actor)
    {
        RequireNational(actor);
        return database.Read(db => Evidence(db, id).Certificate);
    }

    /// <summary>Proves a saved run again from its stored pool.</summary>
    public Verdict Verify(long id, Actor actor)
    {
        RequireNational(actor);
        var (pool, certificate) = database.Read(db => Evidence(db, id));
        return CertificateChecker.Check(pool.ToGraph(), certificate);
    }

    /// <summary>
    /// Records a drop-out or a positive laboratory test, keeps whatever part of the exchange can still go ahead,
    /// and returns everyone else to the pool.
    /// </summary>
    /// <param name="version">The version the caller last saw, so two centres cannot act on stale news.</param>
    public ExchangeView ReportFailure(long exchangeId, FailureReport report, int version, Actor actor)
    {
        ArgumentNullException.ThrowIfNull(report);
        ArgumentNullException.ThrowIfNull(actor);
        return database.Write(db =>
        {
            var (runId, ring, state) = LoadExchange(db, exchangeId, version);
            var graph = Evidence(db, runId).Pool.ToGraph();
            var index = Enumerable.Range(0, graph.Count).ToDictionary(i => graph.Participants[i].Id);
            RequireInvolved(actor, ring, graph, index);

            string about;
            if (report.Withdrawn is { } gone)
            {
                Require(ring.Contains(gone), "not-in-exchange", $"{gone} is not in this exchange.");
                SetStatus(db, gone, "withdrawn");
                about = $"{gone} withdrew";
            }
            else if (report is { ReactionFrom: { } from, ReactionTo: { } to })
            {
                Require(Gives(ring, from, to), "not-in-exchange", $"{from} does not give to {to} in this exchange.");
                Require(graph.Participants[index[to]].Recipient is not null, "not-in-exchange", "The waiting list has no blood sample to test.");
                db.Execute("INSERT OR IGNORE INTO ruled_out VALUES ($from, $to)", ("$from", from), ("$to", to));
                about = $"{from} to {to} reacted";
            }
            else
            {
                throw new KidneyException("bad-request", "Say who withdrew, or which donor and recipient reacted.");
            }

            var ruledOut = db.Query("SELECT donor_entry, patient_entry FROM ruled_out", r => (r.GetString(0), r.GetString(1))).ToHashSet();
            var fallback = FallbackPlanner.Plan(
                graph, [.. ring.Select(id => index[id])],
                m => graph.Participants[m].Id == report.Withdrawn,
                (a, b) => ruledOut.Contains((graph.Participants[a].Id, graph.Participants[b].Id)));
            string[] kept = [.. fallback.Members.Select(m => graph.Participants[m].Id)];
            foreach (var id in ring.Except(kept).Where(id => id != report.Withdrawn))
            {
                SetStatus(db, id, "waiting");
            }

            var next = kept.Length == 0 ? "failed" : "reduced";
            SaveExchange(db, exchangeId, kept, next);
            Record(db, actor, "exchange " + next, exchangeId.ToString(CultureInfo.InvariantCulture), $"{about}; was {state}, {fallback.Transplants} can still go ahead");
            return ViewExchange(db, exchangeId, actor);
        });
    }

    public ExchangeView Complete(long exchangeId, int version, Actor actor)
    {
        RequireNational(actor);
        return database.Write(db =>
        {
            var (_, ring, _) = LoadExchange(db, exchangeId, version);
            foreach (var id in ring)
            {
                SetStatus(db, id, "done");
            }

            SaveExchange(db, exchangeId, ring, "done");
            Record(db, actor, "exchange done", exchangeId.ToString(CultureInfo.InvariantCulture), string.Join(", ", ring));
            return ViewExchange(db, exchangeId, actor);
        });
    }

    /// <summary>Ends a run. Everyone who was in it and is still waiting gains a run, which raises their score next time.</summary>
    public RunView CloseRun(long id, Actor actor)
    {
        RequireNational(actor);
        return database.Write(db =>
        {
            var run = LoadRun(db, id, actor);
            Require(run.State == "open", "wrong-state", $"Run {id} is already closed.");
            var unsettled = run.Exchanges.Count(e => e.State is "proposed" or "reduced");
            Require(unsettled == 0, "unsettled", $"{unsettled} exchange(s) are still neither done nor failed.");
            foreach (var person in Evidence(db, id).Pool.People)
            {
                db.Execute("UPDATE participant SET previous_runs = previous_runs + 1 WHERE id = $id AND status IN ('waiting', 'paused')", ("$id", person.Id));
            }

            db.Execute("UPDATE matching_run SET state = 'closed' WHERE id = $id", ("$id", id));
            Record(db, actor, "run closed", id.ToString(CultureInfo.InvariantCulture), string.Empty);
            return LoadRun(db, id, actor);
        });
    }

    public IReadOnlyList<AuditEntry> Audit(Actor actor, long after, int limit)
    {
        RequireNational(actor);
        return database.Read(db => db.Query(
            "SELECT at, who, action, about, detail FROM audit WHERE id > $after ORDER BY id LIMIT $limit",
            r => new AuditEntry(DateTimeOffset.Parse(r.GetString(0), CultureInfo.InvariantCulture), r.GetString(1), r.GetString(2), r.GetString(3), r.GetString(4)),
            ("$after", after), ("$limit", Math.Clamp(limit, 1, 200))));
    }

    private static Participant ToParticipant(NewParticipant request)
    {
        if (request.DonorAge is < 18 or > 100)
        {
            throw new KidneyException("bad-request", "A living donor has to be between 18 and 100.");
        }

        var donor = new Donor(Blood(request.DonorBlood), AntigenSet.ParseTissueType(request.DonorTissue), request.DonorAge);
        if (request.PatientBlood is null)
        {
            Require(request.PatientTissue is null && request.Antibodies is null, "bad-request", "Patient details need a patient blood group.");
            return new Participant(request.Id, request.Centre, donor, null);
        }

        var tissue = AntigenSet.ParseTissueType(request.PatientTissue ?? string.Empty);
        var antibodies = AntigenSet.Parse(request.Antibodies ?? string.Empty);
        Require(!antibodies.Overlaps(tissue), "bad-request", "A patient cannot have antibodies to their own tissue type.");
        return new Participant(request.Id, request.Centre, donor,
            new Recipient(Blood(request.PatientBlood), tissue, antibodies, ReferenceDonors.Sensitisation(antibodies)));
    }

    private static BloodGroup Blood(string? text) => text switch
    {
        "O" => BloodGroup.O,
        "A" => BloodGroup.A,
        "B" => BloodGroup.B,
        "AB" => BloodGroup.AB,
        _ => throw new KidneyException("bad-request", "A blood group is O, A, B or AB."),
    };

    private static (Participant Person, string Status) Load(Session db, string id) =>
        db.Query("SELECT * FROM participant WHERE id = $id", Read, ("$id", id)) is [var found]
            ? found
            : throw new KidneyException("not-found", $"There is no entry {id}.");

    private static (Participant Person, string Status) Read(SqliteDataReader r)
    {
        var donor = new Donor(Enum.Parse<BloodGroup>(r.GetString(2)), AntigenSet.Parse(r.GetString(3)), r.GetInt32(4));
        var recipient = r.IsDBNull(5)
            ? null
            : new Recipient(Enum.Parse<BloodGroup>(r.GetString(5)), AntigenSet.Parse(r.GetString(6)), AntigenSet.Parse(r.GetString(7)), r.GetInt32(8));
        return (new Participant(r.GetString(0), r.GetString(1), donor, recipient, r.GetInt32(9)), r.GetString(10));
    }

    private static ParticipantView View(Participant p, string status) =>
        new(p.Id, p.Centre, status, p.PreviousRuns, p.Recipient?.Sensitisation, p.IsAltruist);

    private static RunView LoadRun(Session db, long id, Actor actor)
    {
        var rows = db.Query("SELECT created_at, state FROM matching_run WHERE id = $id", r => (r.GetString(0), r.GetString(1)), ("$id", id));
        Require(rows.Count == 1, "not-found", $"There is no run {id}.");
        var centres = Centres(db);
        var exchanges = db.Query("SELECT id, current, state, version FROM exchange WHERE run_id = $id ORDER BY id",
                r => (Id: r.GetInt64(0), Ring: Ids(r.GetString(1)), State: r.GetString(2), Version: r.GetInt32(3)), ("$id", id))
            .Where(e => actor.IsNational || e.Ring.Any(m => centres[m].Centre == actor.Centre))
            .Select(e => View(e.Id, e.Ring, e.State, e.Version, centres, actor))
            .ToArray();
        var goals = actor.IsNational
            ? Evidence(db, id).Certificate.Goals.ToDictionary(g => g.Goal.ToString(), g => g.Best)
            : [];
        return new RunView(id, DateTimeOffset.Parse(rows[0].Item1, CultureInfo.InvariantCulture), rows[0].Item2, exchanges.Sum(e => e.Transplants), goals, exchanges);
    }

    private static ExchangeView ViewExchange(Session db, long id, Actor actor) =>
        db.Query("SELECT current, state, version FROM exchange WHERE id = $id",
            r => View(id, Ids(r.GetString(0)), r.GetString(1), r.GetInt32(2), Centres(db), actor), ("$id", id))[0];

    /// <summary>Donors and recipients from different hospitals must not learn who each other are.</summary>
    private static ExchangeView View(
        long id, string[] ring, string state, int version, Dictionary<string, (string Centre, bool Altruist)> centres, Actor actor)
    {
        string Shown(string entry) => actor.IsNational || centres[entry].Centre == actor.Centre ? entry : Hidden;
        var gifts = ring.Select((from, i) =>
        {
            var to = ring[(i + 1) % ring.Length];
            return centres[to].Altruist
                ? new GiftView(Shown(from), centres[from].Centre, "waiting list", "national")
                : new GiftView(Shown(from), centres[from].Centre, Shown(to), centres[to].Centre);
        }).ToArray();
        return new ExchangeView(id, state, version, gifts.Length, gifts);
    }

    private static Dictionary<string, (string Centre, bool Altruist)> Centres(Session db) =>
        db.Query("SELECT id, centre, patient_blood IS NULL FROM participant", r => (r.GetString(0), r.GetString(1), r.GetBoolean(2)))
            .ToDictionary(x => x.Item1, x => (x.Item2, x.Item3));

    private static (StoredPool Pool, Certificate Certificate) Evidence(Session db, long run) =>
        db.Query("SELECT pool, certificate FROM matching_run WHERE id = $id",
            r => (JsonSerializer.Deserialize<StoredPool>(r.GetString(0), Json)!, JsonSerializer.Deserialize<Certificate>(r.GetString(1), Json)!),
            ("$id", run)) is [var found]
            ? found
            : throw new KidneyException("not-found", $"There is no run {run}.");

    private static (long Run, string[] Ring, string State) LoadExchange(Session db, long id, int version)
    {
        var rows = db.Query("SELECT run_id, current, state, version FROM exchange WHERE id = $id",
            r => (r.GetInt64(0), Ids(r.GetString(1)), r.GetString(2), r.GetInt32(3)), ("$id", id));
        Require(rows.Count == 1, "not-found", $"There is no exchange {id}.");
        var (run, ring, state, current) = rows[0];
        Require(current == version, "stale", $"Exchange {id} has changed since you read it. It is now version {current}.");
        Require(state is "proposed" or "reduced", "wrong-state", $"Exchange {id} is already {state}.");
        return (run, ring, state);
    }

    private static void SaveExchange(Session db, long id, string[] ring, string state) =>
        db.Execute("UPDATE exchange SET current = $ring, state = $state, version = version + 1 WHERE id = $id",
            ("$ring", JsonSerializer.Serialize(ring, Json)), ("$state", state), ("$id", id));

    private static void SetStatus(Session db, string id, string status) =>
        db.Execute("UPDATE participant SET status = $status WHERE id = $id", ("$status", status), ("$id", id));

    private static string[] Ids(string json) => JsonSerializer.Deserialize<string[]>(json, Json)!;

    private static bool Gives(string[] ring, string from, string to)
    {
        var at = Array.IndexOf(ring, from);
        return at >= 0 && ring.Length > 1 && ring[(at + 1) % ring.Length] == to;
    }

    private static void RequireInvolved(Actor actor, string[] ring, CompatibilityGraph graph, Dictionary<string, int> index) =>
        Require(actor.IsNational || ring.Any(id => graph.Participants[index[id]].Centre == actor.Centre),
            "not-found", "There is no such exchange at your centre.");

    private static void RequireCentre(Actor actor, string centre) =>
        Require(actor.IsNational || actor.Centre == centre, "not-found", "There is no such entry at your centre.");

    private static void RequireNational(Actor actor) =>
        Require(actor.IsNational, "forbidden", "Only the national team can do this.");

    private static void Require(bool condition, string code, string message)
    {
        if (!condition)
        {
            throw new KidneyException(code, message);
        }
    }

    private void Record(Session db, Actor actor, string action, string about, string detail) =>
        db.Execute("INSERT INTO audit (at, who, action, about, detail) VALUES ($at, $who, $action, $about, $detail)",
            ("$at", Now()), ("$who", actor.Name), ("$action", action), ("$about", about), ("$detail", detail));

    private string Now() => clock.GetUtcNow().ToString("O", CultureInfo.InvariantCulture);
}

/// <summary>Exactly what a run was given, kept so that its proof can be checked for as long as the record exists.</summary>
public sealed record StoredPool(ImmutableArray<Participant> People, ImmutableArray<string[]> RuledOut)
{
    public CompatibilityGraph ToGraph() =>
        CompatibilityGraph.Build(People, RuledOut.Select(x => (x[0], x[1])).ToHashSet());
}
