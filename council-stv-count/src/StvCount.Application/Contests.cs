using System.Collections.Immutable;
using System.Globalization;
using Microsoft.Data.Sqlite;
using StvCount.Application.Persistence;
using StvCount.Domain;

namespace StvCount.Application;

public sealed record NewContest(string Council, string Ward, int Seats, int VerifiedPapers, ImmutableArray<Candidate> Candidates);

public sealed record Contest(
    long Id, string Council, string Ward, int Seats, int VerifiedPapers, bool Declared, ImmutableArray<Candidate> Candidates);

/// <summary>Where the papers are: the figures a returning officer needs before counting can start.</summary>
public sealed record Progress(int Verified, int Received, int Valid, int Rejected, int AwaitingAdjudicators, int AwaitingReturningOfficer)
{
    public bool ReadyToCount => Received == Verified && AwaitingAdjudicators + AwaitingReturningOfficer == 0 && Valid > 0;
}

public sealed class ContestService(Database database, TimeProvider clock)
{
    public Contest Create(string actor, NewContest request)
    {
        ArgumentNullException.ThrowIfNull(request);
        Validate(request);
        return database.Write(connection =>
        {
            if (connection.Scalar<long>(
                "SELECT count(*) FROM contest WHERE council = $c AND ward = $w", ("$c", request.Council), ("$w", request.Ward)) > 0)
            {
                throw new CountingException(ErrorKind.Conflict, $"{request.Council} already has a contest for {request.Ward}.");
            }

            var id = connection.Scalar<long>(
                """
                INSERT INTO contest (council, ward, seats, verified_papers, created_at)
                VALUES ($council, $ward, $seats, $papers, $at) RETURNING id
                """,
                ("$council", request.Council), ("$ward", request.Ward), ("$seats", request.Seats),
                ("$papers", request.VerifiedPapers), ("$at", Stamp(clock)));
            foreach (var candidate in request.Candidates)
            {
                connection.Run(
                    "INSERT INTO candidate (contest_id, position, name, party) VALUES ($id, $p, $n, $party)",
                    ("$id", id), ("$p", candidate.Position), ("$n", candidate.Name), ("$party", candidate.Party));
            }

            AuditLog.Append(
                connection, clock, id, actor, "contest.created",
                $"{request.Ward}: {request.Seats} seats, {request.Candidates.Length} candidates, {request.VerifiedPapers} papers verified");
            return Load(connection, id);
        });
    }

    public Contest Get(long id) => database.Read(c => Load(c, id));

    public Progress GetProgress(long id) => database.Read(c => LoadProgress(c, Load(c, id)));

    internal static string Stamp(TimeProvider clock) => clock.GetUtcNow().ToString("O", CultureInfo.InvariantCulture);

    internal static Contest Load(SqliteConnection connection, long id)
    {
        var candidates = connection.Query(
            "SELECT position, name, party FROM candidate WHERE contest_id = $id ORDER BY position",
            r => new Candidate(r.GetInt32(0), r.GetString(1), r.GetString(2)), ("$id", id));
        return connection.Query(
            "SELECT council, ward, seats, verified_papers, status FROM contest WHERE id = $id",
            r => new Contest(id, r.GetString(0), r.GetString(1), r.GetInt32(2), r.GetInt32(3), r.GetString(4) == "Declared", [.. candidates]),
            ("$id", id)).SingleOrDefault() ?? throw new CountingException(ErrorKind.NotFound, $"There is no contest {id}.");
    }

    internal static Contest LoadOpen(SqliteConnection connection, long id)
    {
        var contest = Load(connection, id);
        return contest.Declared
            ? throw new CountingException(ErrorKind.Conflict, $"{contest.Ward} has been declared. Only an election court can reopen it.")
            : contest;
    }

    internal static Progress LoadProgress(SqliteConnection connection, Contest contest)
    {
        var counts = connection.Query(
            "SELECT status, count(*) FROM paper WHERE contest_id = $id GROUP BY status",
            r => (Status: r.GetString(0), Papers: r.GetInt32(1)), ("$id", contest.Id)).ToDictionary(r => r.Status, r => r.Papers);
        return new(
            contest.VerifiedPapers, counts.Values.Sum(), counts.GetValueOrDefault("Valid"), counts.GetValueOrDefault("Rejected"),
            counts.GetValueOrDefault("Doubtful"), counts.GetValueOrDefault("Escalated"));
    }

    private static void Validate(NewContest request)
    {
        var problem = request switch
        {
            { Council.Length: 0 } or { Ward.Length: 0 } => "Council and ward are required.",
            { Seats: < 1 or > 5 } => "A ward has between 1 and 5 seats.",
            { VerifiedPapers: < 1 } => "The verified number of papers must be positive.",
            _ when request.Candidates.Length <= request.Seats => "With no more candidates than seats the election is uncontested and is not counted.",
            _ when request.Candidates.Any(c => string.IsNullOrWhiteSpace(c.Name)) => "Every candidate needs a name.",
            _ when request.Candidates.DistinctBy(c => c.Name).Count() != request.Candidates.Length => "Candidate names must be different.",
            _ when !request.Candidates.Select(c => c.Position).SequenceEqual(Enumerable.Range(0, request.Candidates.Length)) =>
                "Candidates must be listed in ballot-paper order.",
            _ => null,
        };
        if (problem is not null)
        {
            throw new CountingException(ErrorKind.Invalid, problem);
        }
    }
}
