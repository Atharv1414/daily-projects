using System.Collections.Immutable;
using System.Text.Json;
using StvCount.Application.Persistence;
using StvCount.Domain;

namespace StvCount.Application;

/// <summary>A decision on a doubtful paper: the preferences it shows, or the ground for rejecting it.</summary>
public sealed record Ruling(ImmutableArray<int>? Ranking, RejectionGround? Ground);

public sealed record DoubtfulPaper(
    string PaperNumber, ImmutableArray<string> Marks, RejectionGround ProposedGround, string Reason, bool Escalated, int RulingsSoFar);

public enum RulingOutcome
{
    AwaitingSecondOpinion,
    Settled,
    Escalated,
}

/// <summary>
/// Two adjudicators rule on each doubtful paper without seeing each other's answer. If they agree
/// the paper is settled; if not, it goes to the returning officer, whose decision is final (rule 45).
/// </summary>
public sealed class Adjudication(Database database, TimeProvider clock)
{
    public IReadOnlyList<DoubtfulPaper> Queue(long contestId, string official, bool isReturningOfficer, int limit) => database.Read(connection =>
    {
        ContestService.Load(connection, contestId);
        return connection.Query(
            """
            SELECT p.paper_no, p.marks, p.ground, p.reason, p.status,
                   (SELECT count(*) FROM ruling r WHERE r.contest_id = p.contest_id AND r.paper_no = p.paper_no)
            FROM paper p
            WHERE p.contest_id = $id AND p.status = $status
              AND NOT EXISTS (SELECT 1 FROM ruling mine
                              WHERE mine.contest_id = p.contest_id AND mine.paper_no = p.paper_no AND mine.official = $me)
            ORDER BY p.paper_no LIMIT $limit
            """,
            r => new DoubtfulPaper(
                r.GetString(0), JsonSerializer.Deserialize<ImmutableArray<string>>(r.GetString(1)),
                Enum.Parse<RejectionGround>(r.GetString(2)), r.GetString(3), r.GetString(4) == "Escalated", r.GetInt32(5)),
            ("$id", contestId), ("$status", isReturningOfficer ? "Escalated" : "Doubtful"), ("$me", official), ("$limit", limit));
    });

    public RulingOutcome Rule(string official, bool isReturningOfficer, long contestId, string paperNumber, Ruling ruling)
    {
        ArgumentNullException.ThrowIfNull(ruling);
        return database.Write(connection =>
        {
            var contest = ContestService.LoadOpen(connection, contestId);
            Validate(ruling, contest.Candidates.Length);
            var status = connection.Scalar<string>(
                "SELECT status FROM paper WHERE contest_id = $id AND paper_no = $no", ("$id", contestId), ("$no", paperNumber))
                ?? throw new CountingException(ErrorKind.NotFound, $"There is no paper {paperNumber}.");
            var wanted = isReturningOfficer ? "Escalated" : "Doubtful";
            if (status != wanted)
            {
                throw new CountingException(ErrorKind.Conflict, $"Paper {paperNumber} is {status}, so it is not waiting for you.");
            }

            var earlier = connection.Query(
                "SELECT official, ranking, ground FROM ruling WHERE contest_id = $id AND paper_no = $no",
                r => (Official: r.GetString(0), Ranking: r.TextOrNull(1), Ground: r.TextOrNull(2)), ("$id", contestId), ("$no", paperNumber));
            if (earlier.Any(e => e.Official == official))
            {
                throw new CountingException(ErrorKind.Conflict, $"You have already ruled on paper {paperNumber}. The second opinion must be somebody else's.");
            }

            var ranking = ruling.Ranking is { } r ? RankingText.Write(r) : null;
            var ground = ruling.Ground?.ToString();
            connection.Run(
                "INSERT INTO ruling (contest_id, paper_no, official, ranking, ground, ruled_at) VALUES ($id, $no, $me, $r, $g, $at)",
                ("$id", contestId), ("$no", paperNumber), ("$me", official), ("$r", ranking), ("$g", ground), ("$at", ContestService.Stamp(clock)));

            var outcome = (isReturningOfficer, earlier.Count) switch
            {
                (true, _) => RulingOutcome.Settled,
                (false, 0) => RulingOutcome.AwaitingSecondOpinion,
                _ when earlier[0].Ranking == ranking && earlier[0].Ground == ground => RulingOutcome.Settled,
                _ => RulingOutcome.Escalated,
            };
            if (outcome == RulingOutcome.Settled)
            {
                connection.Run(
                    """
                    UPDATE paper SET status = $s, ranking = $r, ground = $g
                    WHERE contest_id = $id AND paper_no = $no
                    """,
                    ("$s", ranking is null ? "Rejected" : "Valid"), ("$r", ranking), ("$g", ground), ("$id", contestId), ("$no", paperNumber));
            }
            else if (outcome == RulingOutcome.Escalated)
            {
                connection.Run(
                    "UPDATE paper SET status = 'Escalated' WHERE contest_id = $id AND paper_no = $no", ("$id", contestId), ("$no", paperNumber));
            }

            AuditLog.Append(
                connection, clock, contestId, official, "paper.ruled",
                $"paper {paperNumber}: {(ranking is null ? $"reject, {ground}" : $"count as {ranking}")} ({outcome})");
            return outcome;
        });
    }

    private static void Validate(Ruling ruling, int candidates)
    {
        if (ruling.Ranking is null == ruling.Ground is null)
        {
            throw new CountingException(ErrorKind.Invalid, "Give either the preferences or a ground for rejection, not both.");
        }

        if (ruling.Ranking is { } ranking
            && (ranking.IsDefaultOrEmpty || ranking.Any(c => c < 0 || c >= candidates) || ranking.Distinct().Count() != ranking.Length))
        {
            throw new CountingException(ErrorKind.Invalid, "Preferences must name at least one candidate and none twice.");
        }
    }
}
