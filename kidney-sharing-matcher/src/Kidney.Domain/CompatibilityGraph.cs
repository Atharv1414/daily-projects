using System.Collections.Immutable;
using System.Globalization;
using System.Security.Cryptography;
using System.Text;

namespace Kidney.Domain;

/// <summary>
/// Who could give to whom. An arc i → j means the donor in entry i can give to the recipient in entry j.
/// Every pair also has an arc to every altruist, standing for "this donor gives to the waiting list".
/// </summary>
public sealed class CompatibilityGraph
{
    private readonly bool[] _arc;
    private readonly long[] _score;
    private readonly int[][] _out;

    private CompatibilityGraph(ImmutableArray<Participant> participants, Func<Participant, Participant, bool> allowed)
    {
        Participants = participants;
        var n = participants.Length;
        _arc = new bool[n * n];
        _score = new long[n * n];
        _out = new int[n][];
        var targets = new List<int>();
        for (var i = 0; i < n; i++)
        {
            targets.Clear();
            for (var j = 0; j < n; j++)
            {
                if (i == j || !allowed(participants[i], participants[j]))
                {
                    continue;
                }

                _arc[i * n + j] = true;
                _score[i * n + j] = MatchScore.Of(participants[i], participants[j]);
                targets.Add(j);
            }

            _out[i] = [.. targets];
        }
    }

    public ImmutableArray<Participant> Participants { get; }

    public int Count => Participants.Length;

    /// <summary>Donor-to-recipient matches, leaving out the waiting-list arcs.</summary>
    public int MatchCount
    {
        get
        {
            var total = 0;
            for (var i = 0; i < Count; i++)
            {
                total += _out[i].Count(j => !Participants[j].IsAltruist);
            }

            return total;
        }
    }

    /// <param name="participants">Everyone taking part in the run.</param>
    /// <param name="ruledOut">Donor and recipient entries whose blood samples reacted in the laboratory before.</param>
    public static CompatibilityGraph Build(
        IEnumerable<Participant> participants, IReadOnlySet<(string From, string To)>? ruledOut = null)
    {
        ArgumentNullException.ThrowIfNull(participants);

        // Sorted, so the same people always give the same graph, whatever order they were loaded in.
        ImmutableArray<Participant> ordered = [.. participants.OrderBy(p => p.Id, StringComparer.Ordinal)];
        for (var i = 1; i < ordered.Length; i++)
        {
            if (ordered[i].Id == ordered[i - 1].Id)
            {
                throw new KidneyException("duplicate-id", $"{ordered[i].Id} is in the pool twice.");
            }
        }

        return new CompatibilityGraph(ordered, (from, to) =>
            to.Recipient is null
                ? !from.IsAltruist
                : Compatibility.IsCompatible(from.Donor, to.Recipient) && ruledOut?.Contains((from.Id, to.Id)) != true);
    }

    public bool HasArc(int from, int to) => _arc[from * Count + to];

    public long Score(int from, int to) => _score[from * Count + to];

    public ReadOnlySpan<int> TargetsOf(int from) => _out[from];

    /// <summary>A fingerprint of everything the optimiser can see, so a result can be tied to its input.</summary>
    public string Fingerprint()
    {
        var text = new StringBuilder();
        for (var i = 0; i < Count; i++)
        {
            text.Append(CultureInfo.InvariantCulture, $"{Participants[i].Id}|{(Participants[i].IsAltruist ? 'A' : 'P')}:");
            foreach (var j in _out[i])
            {
                text.Append(CultureInfo.InvariantCulture, $"{j}={Score(i, j)},");
            }

            text.Append('\n');
        }

        return Convert.ToHexStringLower(SHA256.HashData(Encoding.UTF8.GetBytes(text.ToString())));
    }
}
