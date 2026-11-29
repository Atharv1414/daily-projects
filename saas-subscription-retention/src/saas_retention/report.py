"""End-to-end analysis: generate, validate, compute, chart and summarise."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from saas_retention import charts
from saas_retention.cohorts import average_retention_curve, cohort_retention
from saas_retention.data_generator import generate
from saas_retention.drivers import account_months, churn_by_segment, price_rise_effect
from saas_retention.metrics import mrr_movements, revenue_retention
from saas_retention.survival import kaplan_meier, logrank_test, median_survival, survival_at, tenure_table
from saas_retention.validation import validate

DRIVERS = ["plan", "billing", "onboarding_completed", "channel", "region"]


def run_analysis(n_accounts: int = 2500, seed: int = 42, out_dir: Path | None = None) -> dict[str, Any]:
    """Run the full analysis; write charts and ``summary.json`` to ``out_dir`` if given."""
    data = generate(n_accounts=n_accounts, seed=seed)
    accounts, snaps = data.accounts, data.snapshots
    validate(accounts, snaps)

    moves = mrr_movements(snaps)
    retention = revenue_retention(snaps)
    logo_matrix = cohort_retention(snaps, "logo")
    curve = average_retention_curve(logo_matrix)

    end = snaps["month"].max()
    tenure = tenure_table(accounts, end)
    km_by_plan = {
        plan: kaplan_meier(g["duration"].values, g["event"].values) for plan, g in tenure.groupby("plan")
    }
    lr = logrank_test(tenure["duration"].values, tenure["event"].values, tenure["plan"].values)

    am = account_months(accounts, snaps)
    segments = {d: churn_by_segment(am, d) for d in DRIVERS}
    price = price_rise_effect(am, "Starter", "2025-04")

    last12 = moves.iloc[-12:]
    summary: dict[str, Any] = {
        "accounts": int(len(accounts)),
        "account_months": int(len(snaps)),
        "closing_mrr": round(float(moves["closing"].iloc[-1]), 2),
        "arr": round(float(moves["closing"].iloc[-1] * 12), 2),
        "active_accounts": int((snaps["month"] == end).sum()),
        "last_12m": {
            k: round(float(last12[k].sum()), 2)
            for k in ("new", "expansion", "reactivation", "contraction", "churn")
        },
        "avg_monthly_logo_churn_last_12m": round(float(last12["logo_churn_rate"].mean()), 4),
        "nrr_latest": round(float(retention["nrr"].iloc[-1]), 4),
        "grr_latest": round(float(retention["grr"].iloc[-1]), 4),
        "month_3_logo_retention": round(float(curve.get(3, float("nan"))), 4),
        "month_12_logo_retention": round(float(curve.get(12, float("nan"))), 4),
        "survival_12m_by_plan": {p: round(survival_at(km, 12), 4) for p, km in km_by_plan.items()},
        "median_survival_by_plan": {
            p: (None if median_survival(km) == float("inf") else median_survival(km))
            for p, km in km_by_plan.items()
        },
        "logrank_plan": {"statistic": round(lr.statistic, 2), "p_value": lr.p_value, "dof": lr.dof},
        "drivers": {
            d: {
                "monthly_churn": {str(k): round(float(v), 4) for k, v in t["monthly_churn"].items()},
                "chi2_p_value": t.attrs["chi2_p_value"],
            }
            for d, t in segments.items()
        },
        "starter_price_rise": {
            "rate_before": round(price.rate_before, 4),
            "rate_after": round(price.rate_after, 4),
            "z": round(price.z, 2),
            "p_value": price.p_value,
        },
    }

    if out_dir is not None:
        out_dir = Path(out_dir)
        fig_dir = out_dir / "figures"
        charts.mrr_waterfall(moves, fig_dir / "1_mrr_movements.png")
        charts.cohort_heatmap(logo_matrix, fig_dir / "2_cohort_retention.png")
        charts.survival_curves(km_by_plan, fig_dir / "3_survival_by_plan.png")
        charts.churn_drivers(
            {k: segments[k] for k in ("plan", "billing", "onboarding_completed", "channel")},
            fig_dir / "4_churn_drivers.png",
        )
        (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, default=str) + "\n")
    return summary


def format_summary(s: dict[str, Any]) -> str:
    """Human-readable console summary."""
    pct = lambda v: f"{v:.1%}"  # noqa: E731
    lines = [
        "SaaS Subscription Retention - summary",
        "=" * 40,
        f"Accounts analysed        : {s['accounts']:,} ({s['account_months']:,} account-months)",
        f"Closing MRR / ARR        : £{s['closing_mrr']:,.0f} / £{s['arr']:,.0f}",
        f"Active accounts          : {s['active_accounts']:,}",
        f"NRR / GRR (trailing 12m) : {pct(s['nrr_latest'])} / {pct(s['grr_latest'])}",
        f"Avg monthly logo churn   : {pct(s['avg_monthly_logo_churn_last_12m'])}",
        f"Logo retention M3 / M12  : {pct(s['month_3_logo_retention'])}"
        f" / {pct(s['month_12_logo_retention'])}",
        "12-month survival by plan: "
        + ", ".join(f"{p} {pct(v)}" for p, v in s["survival_12m_by_plan"].items()),
        f"Log-rank (plan)          : chi2={s['logrank_plan']['statistic']},"
        f" p={s['logrank_plan']['p_value']:.1e}",
        "",
        "Last 12 months MRR movements (£):",
    ]
    lines += [f"  {k:<13}{v:>12,.0f}" for k, v in s["last_12m"].items()]
    lines.append("")
    lines.append("Monthly churn by driver:")
    for d, info in s["drivers"].items():
        rates = ", ".join(f"{k} {pct(v)}" for k, v in info["monthly_churn"].items())
        lines.append(f"  {d:<21} {rates}  (chi2 p={info['chi2_p_value']:.1e})")
    pr = s["starter_price_rise"]
    lines.append("")
    lines.append(
        f"Starter price rise (Apr 2025): churn {pct(pr['rate_before'])} -> {pct(pr['rate_after'])} "
        f"(z={pr['z']}, p={pr['p_value']:.1e})"
    )
    return "\n".join(lines)


def export_data(out_dir: Path, n_accounts: int = 2500, seed: int = 42) -> tuple[Path, Path]:
    """Write the generated tables to CSV."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = generate(n_accounts=n_accounts, seed=seed)
    a, s = out_dir / "accounts.csv", out_dir / "subscription_snapshots.csv"
    data.accounts.to_csv(a, index=False, date_format="%Y-%m-%d")
    data.snapshots.to_csv(s, index=False, date_format="%Y-%m-%d")
    return a, s


__all__ = ["run_analysis", "format_summary", "export_data"]
