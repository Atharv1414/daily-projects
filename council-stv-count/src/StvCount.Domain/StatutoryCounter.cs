using System.Collections.Immutable;

namespace StvCount.Domain;

/// <summary>
/// The count in rules 46 to 53 of the Scottish Local Government Elections Rules (SSI 2011/399,
/// Schedule 1), known elsewhere as the Weighted Inclusive Gregorian Method. It is a pure function
/// of the papers, the seats and the lots drawn so far: it never draws a lot itself.
/// </summary>
public static class StatutoryCounter
{
    public static int Quota(int validPapers, int seats) => (validPapers / (seats + 1)) + 1;

    public static CountRecord Count(BallotProfile profile, int seats, IReadOnlyCollection<DrawnLot>? lots = null)
    {
        ArgumentNullException.ThrowIfNull(profile);
        ArgumentOutOfRangeException.ThrowIfLessThan(seats, 1);
        if (profile.CandidateCount <= seats)
        {
            throw new ArgumentException("An election is only counted when there are more candidates than seats.", nameof(seats));
        }

        return new Run(profile, seats, lots ?? []).Execute();
    }

    private enum Standing
    {
        Continuing,
        Elected,
        Excluded,
    }

    private sealed class LotNeededException(PendingLot pending) : Exception
    {
        public PendingLot Pending { get; } = pending;
    }

    private sealed class Run
    {
        private const int Exhausted = -1;

        private readonly BallotProfile _profile;
        private readonly int _seats;
        private readonly IReadOnlyCollection<DrawnLot> _lots;
        private readonly VoteValue _quota;
        private readonly Standing[] _standing;
        private readonly bool[] _surplusPending;
        private readonly VoteValue[] _totals;
        private readonly List<Stage> _stages = [];
        private readonly List<int> _elected = [];

        // One entry per ranking: who holds those papers, how far down the ranking they are, what each is worth.
        private readonly int[] _holder;
        private readonly int[] _depth;
        private readonly VoteValue[] _value;

        private VoteValue _nonTransferable;
        private VoteValue _lost;

        public Run(BallotProfile profile, int seats, IReadOnlyCollection<DrawnLot> lots)
        {
            _profile = profile;
            _seats = seats;
            _lots = lots;
            _quota = VoteValue.FromVotes(Quota(profile.ValidPapers, seats));
            _standing = new Standing[profile.CandidateCount];
            _surplusPending = new bool[profile.CandidateCount];
            _totals = new VoteValue[profile.CandidateCount];
            _holder = new int[profile.Rankings.Length];
            _depth = new int[profile.Rankings.Length];
            _value = new VoteValue[profile.Rankings.Length];
        }

        private int Vacancies => _seats - _elected.Count;

        private IEnumerable<int> Continuing => Enumerable.Range(0, _standing.Length).Where(c => _standing[c] == Standing.Continuing);

        private int NextStage => _stages.Count + 1;

        public CountRecord Execute()
        {
            PendingLot? pending = null;
            try
            {
                CountFirstPreferences();
                while (Vacancies > 0)
                {
                    if (Continuing.Count() <= Vacancies)
                    {
                        FillLastVacancies();
                    }
                    else if (Enumerable.Range(0, _totals.Length).Any(c => _surplusPending[c]))
                    {
                        TransferLargestSurplus();
                    }
                    else
                    {
                        ExcludeLowest();
                    }
                }
            }
            catch (LotNeededException needed)
            {
                pending = needed.Pending;
            }

            return new(_seats, _profile.ValidPapers, Quota(_profile.ValidPapers, _seats), [.. _stages], [.. _elected], pending);
        }

        private void CountFirstPreferences()
        {
            for (var i = 0; i < _holder.Length; i++)
            {
                var (ranking, papers) = _profile.Rankings[i];
                _holder[i] = ranking[0];
                _value[i] = VoteValue.One;
                _totals[ranking[0]] += VoteValue.One * papers;
            }

            CloseStage(StageKind.FirstPreferences, null, TieResolution.NotTied, _profile.ValidPapers);
        }

        private void TransferLargestSurplus()
        {
            var waiting = Enumerable.Range(0, _totals.Length).Where(c => _surplusPending[c]).ToArray();
            var highest = waiting.Max(c => _totals[c]);
            var (from, tie) = Resolve([.. waiting.Where(c => _totals[c] == highest)], LotPurpose.SurplusOrder);

            var total = _totals[from];
            var surplus = total - _quota;
            _surplusPending[from] = false;
            _totals[from] = _quota;

            var handedOver = VoteValue.Zero;
            var moved = MovePapers(from, value => VoteValue.TransferValue(surplus, value, total), ref handedOver);
            _lost += surplus - handedOver;
            CloseStage(StageKind.SurplusTransfer, from, tie, moved);
        }

        private void ExcludeLowest()
        {
            var lowest = Continuing.Min(c => _totals[c]);
            var (from, tie) = Resolve([.. Continuing.Where(c => _totals[c] == lowest)], LotPurpose.Exclusion);
            _standing[from] = Standing.Excluded;

            // Rule 53(2): once the last vacancies can be filled, no further transfer is made.
            var moved = 0;
            if (Continuing.Count() > Vacancies)
            {
                var handedOver = VoteValue.Zero;
                _totals[from] = VoteValue.Zero;
                moved = MovePapers(from, value => value, ref handedOver);
            }

            CloseStage(StageKind.Exclusion, from, tie, moved);
        }

        private void FillLastVacancies()
        {
            var rest = InOrderOfVotes(Continuing);
            foreach (var candidate in rest)
            {
                _standing[candidate] = Standing.Elected;
                _elected.Add(candidate);
            }

            _stages.Add(new(
                NextStage, StageKind.LastVacancies, null, TieResolution.NotTied, 0, [.. _totals], _nonTransferable, _lost, rest));
        }

        private int MovePapers(int from, Func<VoteValue, VoteValue> revalue, ref VoteValue handedOver)
        {
            var moved = 0;
            for (var i = 0; i < _holder.Length; i++)
            {
                if (_holder[i] != from)
                {
                    continue;
                }

                var (ranking, papers) = _profile.Rankings[i];
                var depth = _depth[i] + 1;
                while (depth < ranking.Length && _standing[ranking[depth]] != Standing.Continuing)
                {
                    depth++;
                }

                _value[i] = revalue(_value[i]);
                var worth = _value[i] * papers;
                handedOver += worth;
                moved += papers;
                if (depth < ranking.Length)
                {
                    _depth[i] = depth;
                    _holder[i] = ranking[depth];
                    _totals[ranking[depth]] += worth;
                }
                else
                {
                    _holder[i] = Exhausted;
                    _nonTransferable += worth;
                }
            }

            return moved;
        }

        private void CloseStage(StageKind kind, int? subject, TieResolution tie, int moved)
        {
            var reached = InOrderOfVotes(Continuing.Where(c => _totals[c] >= _quota));
            foreach (var candidate in reached)
            {
                _standing[candidate] = Standing.Elected;
                _surplusPending[candidate] = _totals[candidate] > _quota;
                _elected.Add(candidate);
            }

            _stages.Add(new(NextStage, kind, subject, tie, moved, [.. _totals], _nonTransferable, _lost, reached));
        }

        /// <summary>Presentation only: the rules do not rank candidates elected at the same stage.</summary>
        private ImmutableArray<int> InOrderOfVotes(IEnumerable<int> candidates) =>
            [.. candidates.OrderByDescending(c => _totals[c].Units).ThenBy(c => c)];

        private (int Candidate, TieResolution How) Resolve(ImmutableArray<int> tied, LotPurpose purpose)
        {
            if (tied.Length == 1)
            {
                return (tied[0], TieResolution.NotTied);
            }

            var remaining = TieBreaker.LookBack(_stages, tied, purpose);
            if (remaining.Length == 1)
            {
                return (remaining[0], TieResolution.EarlierStage);
            }

            var lot = _lots.FirstOrDefault(l => l.Stage == NextStage && l.Purpose == purpose && l.Tied.SequenceEqual(remaining));
            return lot is not null && remaining.Contains(lot.Chosen)
                ? (lot.Chosen, TieResolution.Lot)
                : throw new LotNeededException(new(NextStage, purpose, remaining));
        }
    }
}
