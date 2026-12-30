using Cgt.Domain;

namespace Cgt.Cli;

/// <summary>The same calculation with one rule left out, as a spreadsheet or a single broker's report would do it.</summary>
public static class Shortcuts
{
    public static IReadOnlyList<(string Name, Func<Client, Statement> Run)> All { get; } =
    [
        ("Each broker worked out alone", c => PerBroker(c, MatchingRules.Law)),
        ("30-day rule left out", c => Statement.For(c.Ledger, c.Incomes, new MatchingRules(ThirtyDay: false, Distributions: true))),
        ("Fund income not added to cost", c => Statement.For(c.Ledger, c.Incomes, new MatchingRules(ThirtyDay: true, Distributions: false))),
        ("All three", c => PerBroker(c, new MatchingRules(ThirtyDay: false, Distributions: false))),
    ];

    private static Statement PerBroker(Client client, MatchingRules rules)
    {
        var actions = client.Ledger.Actions.ToLookup(a => a.Security, StringComparer.Ordinal);
        var results = client.Ledger.Trades
            .GroupBy(t => (t.Account, t.Security))
            .Select(g => SecurityMatcher.Match(g.Key.Security, g, actions[g.Key.Security], rules))
            .ToList();
        return Statement.From(results, client.Incomes);
    }
}
