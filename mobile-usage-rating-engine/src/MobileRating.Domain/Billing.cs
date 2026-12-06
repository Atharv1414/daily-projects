namespace MobileRating.Domain;

/// <summary>One line on a customer bill.</summary>
public sealed record BillLine(string Description, int Items, decimal Amount);

/// <summary>A monthly bill. All amounts are VAT inclusive; <see cref="VatIncluded"/> is the VAT element (1/6 at 20%).</summary>
public sealed record Bill(
    string Msisdn,
    string Cycle,
    string PlanCode,
    IReadOnlyList<BillLine> Lines,
    decimal Total,
    decimal VatIncluded,
    int RatedEvents,
    int LateAdjustments);

/// <summary>A rated record plus the cycle it was rated in, which differs from the bill cycle for late records.</summary>
public sealed record BillableEvent(RatedEvent Rated, BillingCycle RatedCycle);

/// <summary>Builds a bill from rated usage. Rounding to pence happens once per line, never per record.</summary>
public static class BillCalculator
{
    public const decimal VatRate = 0.20m;

    public static Bill Build(Subscriber subscriber, Plan plan, BillingCycle cycle, IReadOnlyCollection<BillableEvent> events)
    {
        ArgumentNullException.ThrowIfNull(subscriber);
        ArgumentNullException.ThrowIfNull(plan);
        ArgumentNullException.ThrowIfNull(events);

        var lines = new List<BillLine>();
        var rental = ProratedRental(plan.MonthlyFee, subscriber.JoinedOn, cycle);
        if (rental > 0)
        {
            var label = rental < plan.MonthlyFee ? $"{plan.Name} (part month from {subscriber.JoinedOn:dd MMM})" : plan.Name;
            lines.Add(new BillLine(label, 1, rental));
        }

        var current = events.Where(e => e.RatedCycle == cycle).Select(e => e.Rated).ToList();
        var late = events.Where(e => e.RatedCycle != cycle).ToList();

        foreach (var group in current.Where(r => r.Charge > 0).GroupBy(r => r.Category).OrderBy(g => g.Key))
        {
            lines.Add(new BillLine(Describe(group.Key), group.Count(), Pence(group.Sum(r => r.Charge))));
        }

        var passes = current.Where(r => r.PassFee > 0).ToList();
        if (passes.Count > 0)
        {
            lines.Add(new BillLine("Europe daily passes", passes.Count, Pence(passes.Sum(r => r.PassFee))));
        }

        foreach (var group in late.Where(e => e.Rated.Total > 0).GroupBy(e => e.RatedCycle).OrderBy(g => g.Key))
        {
            lines.Add(new BillLine($"Late usage from {group.Key}", group.Count(), Pence(group.Sum(e => e.Rated.Total))));
        }

        var total = lines.Sum(l => l.Amount);
        var vat = Pence(total * VatRate / (1 + VatRate));
        return new Bill(subscriber.Msisdn, cycle.ToString(), plan.Code, lines, total, vat, current.Count, late.Count);
    }

    /// <summary>Monthly fee pro-rated by day for a subscriber who joined part-way through the cycle.</summary>
    public static decimal ProratedRental(decimal monthlyFee, DateOnly joinedOn, BillingCycle cycle)
    {
        var first = cycle.FirstDay;
        var last = first.AddDays(cycle.Days - 1);
        if (joinedOn > last)
        {
            return 0m;
        }

        if (joinedOn <= first)
        {
            return monthlyFee;
        }

        var activeDays = last.DayNumber - joinedOn.DayNumber + 1;
        return Pence(monthlyFee * activeDays / cycle.Days);
    }

    public static decimal Pence(decimal amount) => Math.Round(amount, 2, MidpointRounding.AwayFromZero);

    private static string Describe(ChargeCategory c) => c switch
    {
        ChargeCategory.UkCalls => "UK calls beyond allowance",
        ChargeCategory.UkTexts => "UK texts beyond allowance",
        ChargeCategory.UkData => "UK data beyond allowance",
        ChargeCategory.PersonalNumbers => "Calls to 070 personal numbers",
        ChargeCategory.ServiceNumbers => "Calls to 084/087 service numbers",
        ChargeCategory.PremiumRate => "Premium-rate calls (09)",
        ChargeCategory.International => "International calls and texts",
        ChargeCategory.EuRoaming => "Europe roaming",
        ChargeCategory.RestOfWorldRoaming => "Rest of world roaming",
        _ => c.ToString(),
    };
}
