namespace Cgt.Domain;

public enum TradeKind
{
    Buy,
    Sell,

    /// <summary>Shares taken up in a rights issue. A reorganisation, not a purchase: they join the pool and can never be matched with a sale.</summary>
    Rights,
}

/// <summary>What the shares are held in. Only a general account is inside Capital Gains Tax.</summary>
public enum Wrapper
{
    General,
    Isa,
    Pension,
}

/// <summary>One line of a broker's history, already in pounds and already on its UK trade date.</summary>
/// <param name="Id">Broker and broker's reference, for example <c>harbourline/H-1042</c>.</param>
/// <param name="Value">Shares times price, before costs.</param>
/// <param name="Costs">Commission, stamp duty and levies. Added to a purchase, taken off a sale.</param>
public sealed record Trade(
    string Id,
    string Account,
    Wrapper Wrapper,
    TradeKind Kind,
    string Security,
    DateOnly Date,
    Quantity Quantity,
    decimal Value,
    decimal Costs)
{
    public decimal NetAmount => Kind == TradeKind.Sell ? Value - Costs : Value + Costs;
}

/// <summary>Something that happens to every holder of a security on a day, before that day's trading.</summary>
public abstract record CorporateAction(string Security, DateOnly Date);

/// <summary>A split (2 new for 1 old) or a consolidation (1 new for 3 old). Cost is untouched.</summary>
public sealed record ShareSplit(string Security, DateOnly Date, int NewShares, int OldShares) : CorporateAction(Security, Date);

/// <summary>
/// Income kept inside an accumulation fund. The holder pays Income Tax on it although no cash arrives,
/// so it is added to cost. Leaving it out means paying tax on the same money twice.
/// </summary>
public sealed record NotionalDistribution(string Security, DateOnly Date, decimal PerShare) : CorporateAction(Security, Date);

/// <summary>A small return of capital, taken off the cost of the pool.</summary>
public sealed record CapitalReturn(string Security, DateOnly Date, decimal PerShare) : CorporateAction(Security, Date);

/// <summary>Everything needed to work out one person's position.</summary>
public sealed record Ledger(IReadOnlyList<Trade> Trades, IReadOnlyList<CorporateAction> Actions)
{
    public static Ledger Empty { get; } = new([], []);

    public Ledger With(params Trade[] more) => this with { Trades = [.. Trades, .. more] };

    /// <summary>The records as they stood at the end of a day.</summary>
    public Ledger AsAt(DateOnly day) => new(
        [.. Trades.Where(t => t.Date <= day)],
        [.. Actions.Where(a => a.Date <= day)]);
}
