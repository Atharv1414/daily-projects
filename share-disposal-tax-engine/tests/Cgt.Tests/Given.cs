using Cgt.Domain;

namespace Cgt.Tests;

/// <summary>Short ways to write a trade in a test.</summary>
internal static class Given
{
    public const string X = "X";

    private static int counter;

    public static Trade Buy(string date, decimal shares, decimal cost, string security = X, Wrapper wrapper = Wrapper.General, string account = "a") =>
        Make(TradeKind.Buy, date, shares, cost, security, wrapper, account);

    public static Trade Sell(string date, decimal shares, decimal proceeds, string security = X, Wrapper wrapper = Wrapper.General, string account = "a") =>
        Make(TradeKind.Sell, date, shares, proceeds, security, wrapper, account);

    public static Trade Rights(string date, decimal shares, decimal cost) => Make(TradeKind.Rights, date, shares, cost, X, Wrapper.General, "a");

    public static DateOnly Day(string date) => DateOnly.ParseExact(date, "yyyy-MM-dd", null);

    public static SecurityResult Match(IEnumerable<Trade> trades, params CorporateAction[] actions) => SecurityMatcher.Match(X, trades, actions);

    private static Trade Make(TradeKind kind, string date, decimal shares, decimal amount, string security, Wrapper wrapper, string account) =>
        new($"t{Interlocked.Increment(ref counter)}", account, wrapper, kind, security, Day(date), Quantity.From(shares), amount, 0m);
}
