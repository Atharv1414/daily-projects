using System.Collections.Immutable;
using System.Globalization;

namespace StvCount.Domain;

/// <summary>
/// Checks a finished count the way a suspicious agent would: it never asks the counter what to do,
/// it takes the published stages and tests each one against the rules, moving papers one at a time
/// in <see cref="decimal"/>. It shares no arithmetic with <see cref="StatutoryCounter"/>, so one
/// mistake would have to be made twice to get through.
/// </summary>
public static class CountVerifier
{
    private const decimal Place = 0.00001m;

    public static ImmutableArray<string> Check(BallotProfile profile, CountRecord record)
    {
        ArgumentNullException.ThrowIfNull(profile);
        ArgumentNullException.ThrowIfNull(record);
        return [.. new Audit(profile, record).Problems()];
    }

    private sealed class Paper(ImmutableArray<int> ranking)
    {
        public ImmutableArray<int> Ranking { get; } = ranking;

        public int? Holder { get; set; } = ranking[0];

        public decimal Value { get; set; } = 1m;
    }

    private sealed class Audit(BallotProfile profile, CountRecord record)
    {
        private readonly List<Paper> _papers =
            [.. profile.Rankings.SelectMany(r => Enumerable.Range(0, r.Papers).Select(_ => new Paper(r.Ranking)))];

        private readonly HashSet<int> _out = [];
        private readonly List<int> _elected = [];
        private readonly HashSet<int> _surplusDone = [];
        private readonly decimal _quota = Math.Floor((decimal)profile.ValidPapers / (record.Seats + 1)) + 1;

        public IEnumerable<string> Problems()
        {
            if (record.Quota != _quota)
            {
                yield return $"Quota is {record.Quota}, the papers give {_quota}.";
            }

            if (!record.IsComplete)
            {
                yield return "The count is waiting for a lot.";
            }

            var previous = new decimal[profile.CandidateCount];
            foreach (var stage in record.Stages)
            {
                foreach (var problem in CheckDecision(stage, previous).Concat(Replay(stage)))
                {
                    yield return $"Stage {stage.Number}: {problem}";
                }

                previous = [.. stage.Totals.Select(AsDecimal)];
            }

            if (record.IsComplete && (record.Elected.Length != record.Seats || !record.Elected.SequenceEqual(_elected)))
            {
                yield return $"{record.Elected.Length} candidates are declared for {record.Seats} seats, or the order differs from the stages.";
            }
        }

        private IEnumerable<string> CheckDecision(Stage stage, decimal[] before)
        {
            var continuing = Enumerable.Range(0, before.Length).Where(c => !_out.Contains(c) && !_elected.Contains(c)).ToArray();
            var waiting = _elected.Where(c => !_surplusDone.Contains(c) && before[c] > _quota).ToArray();
            var vacancies = record.Seats - _elected.Count;
            switch (stage.Kind)
            {
                case StageKind.SurplusTransfer when stage.Subject is not { } s || !waiting.Contains(s) || before[s] < waiting.Max(c => before[c]):
                    yield return "the surplus moved was not the largest one waiting.";
                    break;
                case StageKind.Exclusion when stage.Subject is not { } x || !continuing.Contains(x) || before[x] > continuing.Min(c => before[c]):
                    yield return "the candidate excluded did not have the fewest votes.";
                    break;
                case StageKind.Exclusion when waiting.Length > 0:
                    yield return "a candidate was excluded while a surplus was waiting.";
                    break;
                case StageKind.LastVacancies when continuing.Length != vacancies:
                    yield return "last vacancies were filled while there was still a contest.";
                    break;
                default:
                    break;
            }

            var level = stage.Kind switch
            {
                StageKind.SurplusTransfer => waiting.Count(c => before[c] == before[stage.Subject ?? 0]),
                StageKind.Exclusion => continuing.Count(c => before[c] == before[stage.Subject ?? 0]),
                _ => 1,
            };
            if (level > 1 && stage.Tie == TieResolution.NotTied)
            {
                yield return $"{level} candidates were level and the record does not say how the tie was settled.";
            }
        }

        private IEnumerable<string> Replay(Stage stage)
        {
            if (stage.Subject is { } subject)
            {
                Move(stage, subject);
            }

            var totals = new decimal[profile.CandidateCount];
            foreach (var paper in _papers)
            {
                if (paper.Holder is { } holder)
                {
                    totals[holder] += paper.Value;
                }
            }

            foreach (var candidate in _surplusDone)
            {
                totals[candidate] = _quota;
            }

            for (var c = 0; c < totals.Length; c++)
            {
                if (totals[c] != AsDecimal(stage.Totals[c]))
                {
                    yield return string.Create(
                        CultureInfo.InvariantCulture, $"candidate {c} is credited with {stage.Totals[c]}, the papers give {totals[c]}.");
                }
            }

            var accounted = stage.Totals.Sum(AsDecimal) + AsDecimal(stage.NonTransferable) + AsDecimal(stage.LostToFractions);
            if (accounted != profile.ValidPapers)
            {
                yield return string.Create(CultureInfo.InvariantCulture, $"{accounted} votes are accounted for, {profile.ValidPapers} were cast.");
            }

            if (stage.Kind != StageKind.LastVacancies)
            {
                var reached = Enumerable.Range(0, totals.Length)
                    .Where(c => totals[c] >= _quota && !_out.Contains(c) && !_elected.Contains(c));
                if (!reached.ToHashSet().SetEquals(stage.Elected))
                {
                    yield return "the candidates deemed elected are not the ones who reached the quota.";
                }
            }

            _elected.AddRange(stage.Elected);
        }

        private void Move(Stage stage, int subject)
        {
            var pile = _papers.Where(p => p.Holder == subject).ToArray();
            var total = pile.Sum(p => p.Value);
            if (stage.Kind == StageKind.SurplusTransfer)
            {
                _surplusDone.Add(subject);
            }
            else
            {
                _out.Add(subject);
                var left = profile.CandidateCount - _out.Count - _elected.Count;
                if (left <= record.Seats - _elected.Count)
                {
                    return;
                }
            }

            foreach (var paper in pile)
            {
                if (stage.Kind == StageKind.SurplusTransfer)
                {
                    var exact = (total - _quota) * paper.Value / total;
                    paper.Value = Math.Floor(exact / Place) * Place;
                }

                var next = paper.Ranking
                    .SkipWhile(c => c != subject)
                    .Skip(1)
                    .Where(c => !_out.Contains(c) && !_elected.Contains(c))
                    .Cast<int?>()
                    .FirstOrDefault();
                paper.Holder = next;
            }
        }

        private static decimal AsDecimal(VoteValue value) => value.Units * Place;
    }
}
