namespace Payroll.Domain;

/// <summary>What PAYE needs to know. "To date" figures are for this employment in this tax year, before this period.</summary>
public sealed record PayeInput(
    TaxCode Code,
    PayPeriod Period,
    decimal TaxablePayThisPeriod,
    decimal TaxablePayToDate,
    decimal TaxPaidToDate);

public sealed record PayeResult(
    decimal Tax,
    decimal TaxDueToDate,
    decimal FreePayToDate,
    decimal TaxableToDate,
    bool Cumulative,
    bool RegulatoryLimitApplied,
    IReadOnlyList<string> Workings);

/// <summary>
/// PAYE by HMRC's exact-percentage method rather than the printed tables. Cumulative codes recalculate the whole
/// year so far every period, which is what makes refunds and catch-up happen automatically; week 1/month 1 codes
/// and week 53 look at this period alone.
/// </summary>
public static class PayeCalculator
{
    public static PayeResult Calculate(PayeInput input, TaxYearRules rules)
    {
        ArgumentNullException.ThrowIfNull(input);
        ArgumentNullException.ThrowIfNull(rules);

        var code = input.Code;
        var periods = PayPeriods.PeriodsPerYear(input.Period.Frequency);
        var cumulative = code.IsCumulative && !input.Period.IsExtraPeriod;
        var n = cumulative ? input.Period.Number : 1;
        var gross = cumulative ? input.TaxablePayToDate + input.TaxablePayThisPeriod : input.TaxablePayThisPeriod;
        var alreadyPaid = cumulative ? input.TaxPaidToDate : 0m;
        var workings = new List<string>
        {
            $"{code} on a {(cumulative ? "cumulative" : "non-cumulative")} basis, period {n} of {periods}",
        };

        if (code.Kind == TaxCodeKind.NoTax)
        {
            workings.Add("NT: no tax deducted");
            return new PayeResult(0m, 0m, 0m, 0m, cumulative, false, workings);
        }

        // Free pay is rounded up and K-code additions rounded up too; both follow HMRC's pay adjustment tables.
        var adjustment = Money.CeilingPence(code.AnnualAdjustment * n / periods);
        var freePay = code.Kind == TaxCodeKind.Allowance ? adjustment : 0m;
        var addedPay = code.Kind == TaxCodeKind.Negative ? adjustment : 0m;
        var taxable = Math.Max(0m, Money.TruncatePounds(gross - freePay + addedPay));
        workings.Add($"pay to date £{gross:N2} - free pay £{freePay:N2} + K addition £{addedPay:N2} = taxable £{taxable:N0}");

        var due = code.Kind == TaxCodeKind.FlatRate
            ? FlatRate(taxable, rules, code, workings)
            : Banded(taxable, rules.BandsFor(code.Regime), n, periods, workings);
        due = Money.TruncatePence(due);

        var tax = due - alreadyPaid;
        var limited = false;
        var limit = Money.TruncatePence(input.TaxablePayThisPeriod * rules.RegulatoryLimit);
        if (code.Kind == TaxCodeKind.Negative && tax > limit)
        {
            workings.Add($"regulatory limit: £{tax:N2} capped at 50% of this period's pay, £{limit:N2}");
            tax = limit;
            limited = true;
        }

        workings.Add($"tax due to date £{due:N2} - paid £{alreadyPaid:N2} = £{tax:N2}");
        return new PayeResult(tax, due, freePay, taxable, cumulative, limited, workings);
    }

    private static decimal FlatRate(decimal taxable, TaxYearRules rules, TaxCode code, List<string> workings)
    {
        var band = rules.BandsFor(code.Regime).FirstOrDefault(b => b.Name == code.FlatBand)
            ?? throw new PayrollException($"No '{code.FlatBand}' band for {code.Regime} in {rules.Year}.");
        workings.Add($"{band.Name} rate {Money.Percent(band.Rate)} on all £{taxable:N0}");
        return taxable * band.Rate;
    }

    private static decimal Banded(decimal taxable, IReadOnlyList<TaxBand> bands, int n, int periods, List<string> workings)
    {
        var tax = 0m;
        var floor = 0m;
        foreach (var band in bands)
        {
            // Band limits are pro-rated to the period and rounded up to whole pounds.
            var ceiling = band.UpTo is { } upTo ? Money.CeilingPounds(upTo * n / periods) : decimal.MaxValue;
            var slice = Math.Max(0m, Math.Min(taxable, ceiling) - floor);
            if (slice > 0m)
            {
                tax += slice * band.Rate;
                workings.Add($"{band.Name} {Money.Percent(band.Rate)} on £{slice:N0}");
            }

            if (taxable <= ceiling)
            {
                break;
            }

            floor = ceiling;
        }

        return tax;
    }
}
