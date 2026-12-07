namespace SmartCharging.Domain;

/// <summary>A broken rule in a schedule. Strategies other than "uncontrolled" must never produce one.</summary>
public sealed record Violation(string Rule, string Detail);

public static class ScheduleValidator
{
    private const double ToleranceKw = 1e-6;

    public static IReadOnlyList<Violation> Check(Schedule schedule)
    {
        var p = schedule.Problem;
        var found = new List<Violation>();
        for (var i = 0; i < p.Sessions.Count; i++)
        {
            var s = p.Sessions[i];
            for (var t = 0; t < p.SlotCount; t++)
            {
                var wh = schedule[i, t];
                if (wh < 0)
                {
                    found.Add(new("non-negative", $"{s.Id} slot {t}: {wh} Wh"));
                }
                else if (wh > 0 && !s.ActiveIn(t))
                {
                    found.Add(new("plugged-in", $"{s.Id} charges in slot {t} outside its window"));
                }
                else if (wh > s.MaxWhPerSlot)
                {
                    found.Add(new("vehicle-rate", $"{s.Id} slot {t}: {Slots.WhToKw(wh):F1} kW > {s.MaxKw} kW"));
                }
            }

            if (schedule.DeliveredWh(i) > s.RequiredWh)
            {
                found.Add(new("over-delivery", $"{s.Id} gets more than it asked for"));
            }
        }

        for (var t = 0; t < p.SlotCount; t++)
        {
            if (schedule.SiteKw(t) > p.SiteHeadroomKw[t] + ToleranceKw)
            {
                found.Add(new("site-capacity", $"slot {t}: {schedule.SiteKw(t):F1} kW > {p.SiteHeadroomKw[t]:F1} kW"));
            }

            foreach (var f in p.Site.Feeders)
            {
                if (schedule.FeederKw(f.Id, t) > f.CapacityKw + ToleranceKw)
                {
                    found.Add(new("feeder-capacity", $"{f.Id} slot {t}: {schedule.FeederKw(f.Id, t):F1} kW > {f.CapacityKw:F1} kW"));
                }
            }
        }

        return found;
    }
}

/// <summary>The numbers a site operator compares strategies on.</summary>
public sealed record ScheduleReport(
    string Strategy,
    double DeliveredKwh,
    double UnmetKwh,
    decimal CostPounds,
    decimal AveragePencePerKwh,
    double CarbonKg,
    double PeakSiteKw,
    int CapacityBreaches,
    double FleetFullyChargedPercent,
    double FloorsMetPercent,
    double FlexTurnDownKwh)
{
    public static ScheduleReport From(Schedule schedule, IReadOnlyList<bool>? flexSlots = null)
    {
        var p = schedule.Problem;
        long delivered = 0;
        long unmet = 0;
        var cost = 0m;
        var carbon = 0.0;
        var peak = 0.0;
        for (var t = 0; t < p.SlotCount; t++)
        {
            peak = Math.Max(peak, schedule.SiteKw(t));
        }

        var fleet = 0;
        var fleetFull = 0;
        var floorsMet = 0;
        for (var i = 0; i < p.Sessions.Count; i++)
        {
            var s = p.Sessions[i];
            var got = schedule.DeliveredWh(i);
            delivered += got;
            unmet += Math.Max(0, s.RequiredWh - got);
            if (s.Priority == Priority.Fleet)
            {
                fleet++;
                fleetFull += got >= s.RequiredWh ? 1 : 0;
            }

            floorsMet += got >= s.FloorWh ? 1 : 0;
            for (var t = 0; t < p.SlotCount; t++)
            {
                var kwh = schedule[i, t] / 1000m;
                cost += kwh * p.PricePencePerKwh[t] / 100m;
                carbon += (double)kwh * p.CarbonGramsPerKwh[t] / 1000.0;
            }
        }

        var breaches = ScheduleValidator.Check(schedule).Count(v => v.Rule is "site-capacity" or "feeder-capacity");
        var flex = 0.0;
        if (flexSlots is not null)
        {
            // Turn-down is measured against what the site would have drawn uncontrolled in those slots.
            var reference = new UncontrolledStrategy().Plan(p);
            for (var t = 0; t < p.SlotCount && t < flexSlots.Count; t++)
            {
                if (flexSlots[t])
                {
                    flex += Math.Max(0, reference.SiteKw(t) - schedule.SiteKw(t)) * Slots.SlotHours;
                }
            }
        }

        var deliveredKwh = delivered / 1000.0;
        return new ScheduleReport(
            schedule.Strategy,
            Math.Round(deliveredKwh, 1),
            Math.Round(unmet / 1000.0, 1),
            Math.Round(cost, 2),
            delivered == 0 ? 0m : Math.Round(cost * 100m / (decimal)deliveredKwh, 2),
            Math.Round(carbon, 1),
            Math.Round(peak, 1),
            breaches,
            fleet == 0 ? 100 : Math.Round(100.0 * fleetFull / fleet, 1),
            p.Sessions.Count == 0 ? 100 : Math.Round(100.0 * floorsMet / p.Sessions.Count, 1),
            Math.Round(flex, 1));
    }
}
