using System.Globalization;
using System.Text;

namespace OrderSaga.Sim;

/// <summary>Renders a chaos run as a plain-text report (the same text pasted into the README).</summary>
public static class Report
{
    public static string Render(ChaosResult r)
    {
        ArgumentNullException.ThrowIfNull(r);
        var c = CultureInfo.InvariantCulture;
        var s = r.Settings;
        var sb = new StringBuilder();
        sb.AppendLine(c, $"Chaos run: {s.Orders:N0} orders, {s.Workers} engines, seed {s.Seed}");
        sb.AppendLine(c, $"  faults: 503 rate {s.UnavailableRate:P0}, lost-reply rate {s.LostReplyRate:P0}, crash-after-step {s.CrashRate:P0}, cancel {s.CancelRate:P0}");
        sb.AppendLine();
        var finished = r.Statuses.Sum(x => x.Count);
        foreach (var status in r.Statuses)
        {
            sb.AppendLine(c, $"  {status.Status,-12} {status.Count,7:N0}  {(double)status.Count / Math.Max(finished, 1),6:P1}");
        }

        sb.AppendLine();
        sb.AppendLine("  Why orders were unwound:");
        foreach (var (reason, count) in r.FailureReasons)
        {
            sb.AppendLine(c, $"    {reason,-24} {count,6:N0}");
        }

        sb.AppendLine();
        sb.AppendLine(c, $"  {"action",-22} {"tries",7} {"ok",7} {"503",6} {"unknown",8} {"refused",8} {"p50 ms",8} {"p95 ms",8}");
        foreach (var step in r.Metrics.Steps)
        {
            sb.AppendLine(c, $"  {step.Action,-22} {step.Calls,7:N0} {step.Succeeded,7:N0} {step.Transient,6:N0} {step.Unknown,8:N0} {step.Permanent,8:N0} {step.P50Ms,8:0.00} {step.P95Ms,8:0.00}");
        }

        sb.AppendLine();
        sb.AppendLine(c, $"  injected: {r.FaultsUnavailable:N0} x 503, {r.FaultsLostReplies:N0} lost replies (applied, reply dropped), {r.Metrics.SimulatedCrashes:N0} engine crashes");
        sb.AppendLine(c, $"  cancellations: {r.CancelAccepted:N0} accepted, {r.CancelRefused:N0} refused (already at payment capture or finished)");
        sb.AppendLine(c, $"  leases lost: {r.Metrics.LeasesLost:N0}; rounds: {r.Rounds:N0}; simulated time {r.SimulatedTime.TotalMinutes:0.0} min");
        sb.AppendLine(c, $"  wall time {r.Wall.TotalSeconds:0.00}s = {finished / Math.Max(r.Wall.TotalSeconds, 1e-9):N0} sagas/s, {r.Metrics.Steps.Sum(x => x.Calls) / Math.Max(r.Wall.TotalSeconds, 1e-9):N0} step tries/s");
        sb.AppendLine();
        sb.AppendLine(c, $"  invariants: {(r.Invariants.Holds ? "all hold" : "VIOLATED")} across {r.Invariants.SagasChecked:N0} finished sagas");
        foreach (var v in r.Invariants.Violations.Take(20))
        {
            sb.AppendLine(c, $"    {v}");
        }

        return sb.ToString();
    }
}
