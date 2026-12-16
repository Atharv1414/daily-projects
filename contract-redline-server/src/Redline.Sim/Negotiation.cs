using Redline.Core.Crdt;

namespace Redline.Sim;

public sealed record NegotiationResult(
    bool Converged, int Operations, int Characters, int Delivered, int Duplicates, int MostBuffered, IReadOnlyList<Op> Log, string Fingerprint);

/// <summary>
/// People on two sides edit at random while the network delays, repeats and reorders what they send.
/// Every copy has to end up identical.
/// </summary>
public static class Negotiation
{
    private static readonly string[] Words =
        ["shall", "Supplier", "Buyer", "30 days", "£250,000", "written notice", "liability", "Term", "reasonable", "not", "é", "📎"];

    public static NegotiationResult Run(int people, int rounds, int seed, string? draft = null)
    {
        ArgumentOutOfRangeException.ThrowIfLessThan(people, 2);
        var random = new Random(seed);
        var start = new InsertOp(
            new OpId(0, 1), "draft", null, null, Side.Right,
            draft ?? string.Concat(Enumerable.Repeat("The Supplier shall deliver the Goods within 30 days. ", 8)));
        var sessions = Enumerable.Range(1, people).Select(i => new DraftSession(i, i % 2 == 0 ? "seller" : "buyer", [start])).ToList();
        var inFlight = sessions.ConvertAll(_ => new List<Op>());
        var log = new List<Op> { start };
        var (delivered, duplicates, mostBuffered) = (0, 0, 0);

        for (var round = 0; round < rounds; round++)
        {
            var me = sessions[random.Next(people)];
            var sent = me.Outbox.Count;
            Act(me, random);
            foreach (var op in me.Outbox.Skip(sent))
            {
                log.Add(op);
                for (var i = 0; i < people; i++)
                {
                    if (sessions[i] != me)
                    {
                        inFlight[i].Add(op);
                        if (random.Next(10) == 0)
                        {
                            inFlight[i].Add(op);
                        }
                    }
                }
            }

            // Each person receives a few random messages, or none for a while.
            for (var i = 0; i < people; i++)
            {
                for (var n = random.Next(4); n > 0 && inFlight[i].Count > 0; n--)
                {
                    Deliver(i, random.Next(inFlight[i].Count));
                }
            }
        }

        for (var i = 0; i < people; i++)
        {
            while (inFlight[i].Count > 0)
            {
                Deliver(i, random.Next(inFlight[i].Count));
            }
        }

        var prints = sessions.ConvertAll(s => s.Document.Fingerprint());
        return new NegotiationResult(
            prints.TrueForAll(p => p == prints[0]) && sessions.TrueForAll(s => s.Document.BufferedCount == 0),
            log.Count, sessions[0].Document.CharacterCount, delivered, duplicates, mostBuffered, log, prints[0]);

        void Deliver(int person, int at)
        {
            var op = inFlight[person][at];
            inFlight[person].RemoveAt(at);
            delivered++;
            if (sessions[person].Document.Apply(op) == ApplyResult.Duplicate)
            {
                duplicates++;
            }

            mostBuffered = Math.Max(mostBuffered, sessions[person].Document.BufferedCount);
        }
    }

    private static void Act(DraftSession me, Random random)
    {
        var text = me.Document.ScreenText();
        var at = WholeCharacter(text, random.Next(text.Length + 1));
        var end = WholeCharacter(text, Math.Min(text.Length, at + random.Next(1, 25)));
        var word = Words[random.Next(Words.Length)];
        switch (random.Next(10))
        {
            case < 4:
                me.Insert(at, word);
                for (var i = random.Next(4); i > 0; i--)
                {
                    at += word.Length;
                    me.Insert(at, word = Words[random.Next(Words.Length)]);
                }

                break;
            case < 6 when end > at:
                me.Delete(at, end - at);
                break;
            case 6 when end > at:
                me.Replace(at, end - at, word);
                break;
            default:
                var theirs = me.Document.Changes()
                    .Where(c => c.Party != me.Party && c.Status is not (ChangeStatus.Accepted or ChangeStatus.Withdrawn)).ToList();
                if (theirs.Count > 0)
                {
                    var change = theirs[random.Next(theirs.Count)].Id;
                    _ = random.Next(3) == 0 ? me.Reject(change) : me.Accept(change);
                }

                break;
        }
    }

    private static int WholeCharacter(string text, int at) =>
        at > 0 && at < text.Length && char.IsLowSurrogate(text[at]) ? at - 1 : at;
}
