using System.Security.Cryptography;
using System.Text;
using Kidney.Domain;

namespace Kidney.Application;

/// <param name="Leaving">Chance per quarter that a pair leaves for another reason.</param>
/// <param name="DropOut">Chance that a chosen entry cannot go ahead, through illness or a change of mind.</param>
/// <param name="ReactionBase">Chance that a laboratory test rules out a match that looked fine on paper.</param>
/// <param name="ReactionPerSensitisation">Extra chance for a fully sensitised recipient.</param>
public sealed record SimulationSettings(
    int Quarters = 20,
    int StartingPairs = 180,
    int PairsPerQuarter = 45,
    int AltruistsPerQuarter = 6,
    double Leaving = 0.10,
    double DropOut = 0.12,
    double ReactionBase = 0.06,
    double ReactionPerSensitisation = 0.24);

public sealed record SimulationResult(string Policy, int Identified, int Completed, int Saved, int HardToMatch, int WaitingList, int ThreeWays, int Exchanges)
{
    public double Lost => Identified == 0 ? 0 : 1 - (double)Completed / Identified;
}

/// <summary>
/// Runs the scheme for several years under one way of choosing. Arrivals, drop-outs and laboratory results
/// depend only on who is involved and when, so every policy meets exactly the same luck.
/// </summary>
public sealed class Simulator(int seed, SimulationSettings settings)
{
    private const int HardToMatchFrom = 85;

    public SimulationResult Run(string name, Func<CompatibilityGraph, IReadOnlyList<Exchange>> choose)
    {
        ArgumentNullException.ThrowIfNull(choose);
        var generator = new PoolGenerator(seed);
        var pool = generator.Pairs(settings.StartingPairs).ToDictionary(p => p.Id);
        var ruledOut = new HashSet<(string, string)>();
        var result = new SimulationResult(name, 0, 0, 0, 0, 0, 0, 0);
        for (var quarter = 0; quarter < settings.Quarters; quarter++)
        {
            foreach (var arrival in generator.Pairs(settings.PairsPerQuarter).Concat(generator.Altruists(settings.AltruistsPerQuarter)))
            {
                pool.Add(arrival.Id, arrival);
            }

            var graph = CompatibilityGraph.Build(pool.Values, ruledOut);
            var chosen = choose(graph);
            var used = new HashSet<int>();
            foreach (var exchange in chosen)
            {
                result = Settle(graph, exchange, quarter, ruledOut, pool, used, result);
            }

            // An altruist who was not needed gives to the waiting list at once.
            for (var i = 0; i < graph.Count; i++)
            {
                var person = graph.Participants[i];
                if (person.IsAltruist && !used.Contains(i) && pool.Remove(person.Id))
                {
                    result = result with { Completed = result.Completed + 1, Identified = result.Identified + 1, WaitingList = result.WaitingList + 1 };
                }
            }

            foreach (var person in pool.Values.ToArray())
            {
                if (Chance("leave", quarter, person.Id) < settings.Leaving)
                {
                    pool.Remove(person.Id);
                }
                else
                {
                    pool[person.Id] = person with { PreviousRuns = person.PreviousRuns + 1 };
                }
            }
        }

        return result;
    }

    private SimulationResult Settle(
        CompatibilityGraph graph, Exchange exchange, int quarter, HashSet<(string, string)> ruledOut,
        Dictionary<string, Participant> pool, HashSet<int> used, SimulationResult result)
    {
        used.UnionWith(exchange.Members);
        var ids = exchange.Members.ToDictionary(m => m, m => graph.Participants[m].Id);
        bool IsOut(int m) => Chance("drop", quarter, ids[m]) < settings.DropOut;
        bool IsBlocked(int from, int to)
        {
            if (graph.Participants[to].Recipient is not { } recipient)
            {
                return false;
            }

            var risk = settings.ReactionBase + settings.ReactionPerSensitisation * recipient.Sensitisation / 100.0;
            var reacts = Chance("reaction", 0, ids[from] + ">" + ids[to]) < risk;
            if (reacts)
            {
                ruledOut.Add((ids[from], ids[to]));
            }

            return reacts;
        }

        var stands = true;
        for (var i = 0; i < exchange.Size; i++)
        {
            var (from, to) = (exchange.Members[i], exchange.Members[(i + 1) % exchange.Size]);
            stands &= !IsOut(from) && !IsBlocked(from, to);
        }

        var members = exchange.Members;
        var done = exchange.Size;
        if (!stands)
        {
            var fallback = FallbackPlanner.Plan(graph, exchange.Members, IsOut, IsBlocked);
            members = fallback.Members;
            done = fallback.Transplants;
            result = result with { Saved = result.Saved + done };
        }

        foreach (var m in members)
        {
            pool.Remove(ids[m]);
        }

        return result with
        {
            Identified = result.Identified + exchange.Size,
            Completed = result.Completed + done,
            HardToMatch = result.HardToMatch + members.Count(m => graph.Participants[m].Recipient?.Sensitisation >= HardToMatchFrom),
            WaitingList = result.WaitingList + (members.Any(m => graph.Participants[m].IsAltruist) ? 1 : 0),
            ThreeWays = result.ThreeWays + (exchange.Size == 3 ? 1 : 0),
            Exchanges = result.Exchanges + 1,
        };
    }

    /// <summary>A number from 0 to 1 that depends only on the seed and what it is about.</summary>
    private double Chance(string what, int quarter, string who)
    {
        Span<byte> hash = stackalloc byte[32];
        SHA256.HashData(Encoding.UTF8.GetBytes(FormattableString.Invariant($"{seed}|{what}|{quarter}|{who}")), hash);
        return BitConverter.ToUInt32(hash) / (double)uint.MaxValue;
    }
}
