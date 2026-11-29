namespace Payroll.Domain;

public sealed record StudentLoanResult(decimal Undergraduate, decimal Postgraduate, StudentLoanType? PlanUsed, IReadOnlyList<string> Workings)
{
    public decimal Total => Undergraduate + Postgraduate;
}

/// <summary>
/// Student and postgraduate loan deductions. Non-cumulative, on NI-able earnings, rounded down to whole pounds.
/// Someone can hold several undergraduate plans; HMRC says deduct once, at the lowest threshold among them.
/// A postgraduate loan is deducted on top.
/// </summary>
public static class StudentLoanCalculator
{
    public static StudentLoanResult Calculate(
        IReadOnlyCollection<StudentLoanType> plans, decimal niableEarnings, PayFrequency frequency, TaxYearRules rules)
    {
        ArgumentNullException.ThrowIfNull(plans);
        ArgumentNullException.ThrowIfNull(rules);
        var periods = PayPeriods.PeriodsPerYear(frequency);
        var workings = new List<string>();

        var undergraduate = plans.Where(p => p != StudentLoanType.Postgraduate).Distinct().Select(rules.Plan)
            .OrderBy(p => p.AnnualThreshold).FirstOrDefault();
        var ug = 0m;
        if (undergraduate is not null)
        {
            ug = Deduct(undergraduate, niableEarnings, periods, workings);
        }

        var pg = 0m;
        if (plans.Contains(StudentLoanType.Postgraduate))
        {
            pg = Deduct(rules.Plan(StudentLoanType.Postgraduate), niableEarnings, periods, workings);
        }

        return new StudentLoanResult(ug, pg, undergraduate?.Type, workings);
    }

    private static decimal Deduct(StudentLoanPlan plan, decimal earnings, int periods, List<string> workings)
    {
        var threshold = plan.AnnualThreshold / periods;
        var amount = Math.Max(0m, decimal.Floor((earnings - threshold) * plan.Rate));
        workings.Add($"{plan.Type}: (£{earnings:N2} - £{threshold:N2}) x {Money.Percent(plan.Rate)} = £{amount:N0}");
        return amount;
    }
}
