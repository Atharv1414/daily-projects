using Cgt.Domain;

namespace Cgt.Api;

public sealed record NewInvestor(string Id, string Name, decimal LossesBroughtForward = 0m);

public sealed record IncomeRequest(decimal TaxableIncome);

public sealed record VoidRequest(string TradeId, string Reason);

public sealed record FileRequest(DateOnly AsAt);

/// <param name="Kind">split, distribution or capital-return.</param>
public sealed record ActionRequest(string Security, DateOnly Date, string Kind, int? NewShares, int? OldShares, decimal? PerShare)
{
    public CorporateAction ToAction() => (Kind, NewShares, OldShares, PerShare) switch
    {
        ("split", > 0 and var n, > 0 and var o, null) => new ShareSplit(Application.Isin.Parse(Security), Date, n, o),
        ("distribution", null, null, > 0m and var p) => new NotionalDistribution(Application.Isin.Parse(Security), Date, p),
        ("capital-return", null, null, > 0m and var p) => new CapitalReturn(Application.Isin.Parse(Security), Date, p),
        _ => throw new CgtException("Send a split with newShares and oldShares, or a distribution or capital-return with perShare."),
    };
}

public sealed record WhatIfRequest(TradeKind Kind, string Security, DateOnly Date, decimal Shares, decimal Price, decimal Costs = 0m);

public sealed record PartView(string Rule, decimal Shares, DateOnly? AcquiredOn, decimal Proceeds, decimal Cost, decimal Gain);

public sealed record DisposalView(string Security, DateOnly Date, decimal Shares, decimal Proceeds, decimal Cost, decimal Gain, bool Provisional, DateOnly SettledFrom, IReadOnlyList<PartView> Parts)
{
    public static DisposalView From(Disposal d, DateOnly today) => new(
        d.Security,
        d.Date,
        d.Quantity.ToDecimal(),
        d.Proceeds,
        d.Cost,
        d.Gain,
        d.IsProvisionalOn(today),
        d.SettledFrom,
        [.. d.Parts.Select(p => new PartView(p.Rule.ToString(), p.Quantity.ToDecimal(), p.AcquiredOn, p.Proceeds, p.Cost, p.Gain))]);
}

public sealed record YearView(
    string TaxYear,
    decimal Proceeds,
    decimal Gains,
    decimal Losses,
    decimal ExemptAmountUsed,
    decimal EarlierLossesUsed,
    decimal TaxableGain,
    decimal LossesCarriedForward,
    DateOnly LastDayToClaimLosses,
    decimal? TaxableIncome,
    TaxRange Tax,
    IReadOnlyList<TaxSlice> Slices,
    bool MustReport,
    IReadOnlyList<DisposalView> Disposals)
{
    public static YearView From(YearResult y, DateOnly today) => new(
        y.Year.ToString(),
        y.Proceeds,
        y.Gains,
        y.Losses,
        y.ExemptAmountUsed,
        y.EarlierLossesUsed,
        y.TaxableGain,
        y.LossesCarriedForward,
        y.Year.LastDayToClaimLoss,
        y.TaxableIncome,
        y.Tax,
        y.Slices,
        y.MustReport,
        [.. y.Disposals.Select(d => DisposalView.From(d, today))]);
}

public sealed record HoldingView(string Security, decimal Shares, decimal Cost, decimal AverageCost);

public sealed record WhatIfView(decimal GainChange, TaxRange TaxBefore, TaxRange TaxAfter, IReadOnlyList<DisposalView> ChangedDisposals);

public sealed record AllowanceView(string TaxYear, decimal ExemptAmountLeft, string MostShares);
