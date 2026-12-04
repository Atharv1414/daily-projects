using Screening.Application.Pipeline;
using Screening.Domain;

namespace Screening.Application.Seeding;

public sealed record TypologyRecall(string Typology, int Payments, int Caught, int Victims, int VictimsProtected);

public sealed record EvaluationResult(
    string Name,
    int Payments,
    int Scams,
    int Flagged,
    int TruePositives,
    int FalsePositives,
    double Precision,
    double Recall,
    double ValueRecall,
    double InterventionRate,
    double FalsePositivesPer1000Genuine,
    double VictimProtectionRate,
    IReadOnlyList<TypologyRecall> ByTypology,
    IReadOnlyList<(string Code, int Count)> FalsePositiveSignals)
{
    /// <summary>Genuine payments stopped for each scam payment caught: what each catch costs in customer friction.</summary>
    public double FalsePositiveRatio => TruePositives == 0 ? double.PositiveInfinity : (double)FalsePositives / TruePositives;
}

/// <summary>
/// Replays the synthetic stream in time order through the same <see cref="RiskEngine"/> and <see cref="ProfileStore"/>
/// the service uses, without a database, and scores every decision against the ground truth. Only payments after the
/// warm-up are counted. With <c>feedback</c> on, analysts' outcomes flow back the way they do in the service:
/// a released genuine payment trusts the payee, a confirmed scam puts the receiving account on the mule list.
/// </summary>
public static class Evaluator
{
    public static EvaluationResult Run(SyntheticBank bank, RiskThresholds thresholds, DateTimeOffset countFrom, bool feedback = true, string name = "rules")
    {
        ArgumentNullException.ThrowIfNull(bank);
        var store = new ProfileStore();
        foreach (var c in bank.Customers)
        {
            store.AddCustomer(c.Id, c.Vulnerable);
        }

        var directory = bank.Directory.ToDictionary(d => new AccountRef(d.SortCode, d.AccountNumber).Key, StringComparer.Ordinal);
        var outcomes = new List<(LabelledPayment Payment, bool Flagged)>();
        var fpSignals = new Dictionary<string, int>(StringComparer.Ordinal);
        foreach (var p in bank.Payments)
        {
            var key = p.Request.Payee.Key;
            var holder = directory.GetValueOrDefault(key);
            var cop = PayeeNameMatcher.Check(p.Request.PayeeName, p.Request.PayeeKind, holder?.HolderName, holder?.Kind ?? AccountKind.Personal);
            var input = new ScreeningInput(p.Request.CustomerId, p.Request.Payee, p.Request.Amount, p.Request.Reference, p.Request.Channel, p.Request.NewDevice, p.At, cop, store.IsMule(key), holder?.Kind ?? AccountKind.Personal);
            var profile = store.Customer(p.Request.CustomerId)!;
            var assessment = RiskEngine.Assess(input, profile, store.Beneficiary(key), thresholds);
            var flagged = assessment.Decision != Decision.Release;
            store.Record(p.Request.CustomerId, new PaymentEvent(p.At, p.Request.Amount, key), released: !flagged);
            if (feedback && flagged)
            {
                if (p.IsScam)
                {
                    store.MarkMule(key);
                }
                else
                {
                    profile.TrustPayee(key);
                }
            }

            if (p.At >= countFrom)
            {
                outcomes.Add((p, flagged));
                if (flagged && !p.IsScam)
                {
                    foreach (var s in assessment.Signals)
                    {
                        fpSignals[s.Code] = fpSignals.GetValueOrDefault(s.Code) + 1;
                    }
                }
            }
        }

        return Score(name, outcomes, fpSignals);
    }

    /// <summary>The kind of single rule many banks started with: hold any new payee at £1,000 or more.</summary>
    public static EvaluationResult NaiveBaseline(SyntheticBank bank, DateTimeOffset countFrom)
    {
        ArgumentNullException.ThrowIfNull(bank);
        var seen = new HashSet<(long, string)>();
        var outcomes = new List<(LabelledPayment, bool)>();
        foreach (var p in bank.Payments)
        {
            var isNew = seen.Add((p.Request.CustomerId, p.Request.Payee.Key));
            var flagged = isNew && p.Request.Amount >= Money.FromPounds(1_000);
            if (p.At >= countFrom)
            {
                outcomes.Add((p, flagged));
            }
        }

        return Score("baseline: new payee >= £1,000", outcomes, new Dictionary<string, int>(StringComparer.Ordinal) { ["NEW_PAYEE"] = outcomes.Count(o => o.Item2 && !o.Item1.IsScam) });
    }

    private static EvaluationResult Score(string name, List<(LabelledPayment Payment, bool Flagged)> outcomes, Dictionary<string, int> fpSignals)
    {
        var scams = outcomes.Where(o => o.Payment.IsScam).ToList();
        var genuine = outcomes.Count - scams.Count;
        var tp = scams.Count(o => o.Flagged);
        var fp = outcomes.Count(o => o.Flagged && !o.Payment.IsScam);
        var flagged = tp + fp;
        var scamValue = scams.Sum(o => o.Payment.Request.Amount.Pence);
        var caughtValue = scams.Where(o => o.Flagged).Sum(o => o.Payment.Request.Amount.Pence);
        var victims = scams.GroupBy(o => o.Payment.VictimCase).ToList();
        var byTypology = scams.GroupBy(o => o.Payment.Typology!)
            .Select(g => new TypologyRecall(
                g.Key, g.Count(), g.Count(o => o.Flagged),
                g.Select(o => o.Payment.VictimCase).Distinct().Count(),
                g.GroupBy(o => o.Payment.VictimCase).Count(v => v.Any(o => o.Flagged))))
            .OrderBy(t => t.Typology, StringComparer.Ordinal).ToList();

        return new EvaluationResult(
            name,
            outcomes.Count,
            scams.Count,
            flagged,
            tp,
            fp,
            flagged == 0 ? 0 : Math.Round((double)tp / flagged, 4),
            scams.Count == 0 ? 0 : Math.Round((double)tp / scams.Count, 4),
            scamValue == 0 ? 0 : Math.Round((double)caughtValue / scamValue, 4),
            outcomes.Count == 0 ? 0 : Math.Round((double)flagged / outcomes.Count, 4),
            genuine == 0 ? 0 : Math.Round(1000.0 * fp / genuine, 2),
            victims.Count == 0 ? 0 : Math.Round((double)victims.Count(v => v.Any(o => o.Flagged)) / victims.Count, 4),
            byTypology,
            [.. fpSignals.OrderByDescending(kv => kv.Value).ThenBy(kv => kv.Key, StringComparer.Ordinal).Select(kv => (kv.Key, kv.Value))]);
    }
}
