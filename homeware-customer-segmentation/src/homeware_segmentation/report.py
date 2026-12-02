"""End-to-end analysis: clean -> RFM -> clusters -> hold-out test -> basket rules -> outputs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from homeware_segmentation import charts
from homeware_segmentation.basket import association_rules, baskets
from homeware_segmentation.cleaning import CleaningReport, clean_orders
from homeware_segmentation.clustering import ClusterResult, cluster_customers
from homeware_segmentation.rfm import (
    holdout_evaluation,
    lorenz_curve,
    revenue_concentration,
    rfm_table,
    score_rfm,
    segment_summary,
)


@dataclass
class AnalysisResult:
    """Everything the analysis produces, for the CLI, tests and charts."""

    cleaning: CleaningReport
    as_of: pd.Timestamp
    scored: pd.DataFrame
    segments: pd.DataFrame
    concentration: dict[str, float]
    holdout: pd.DataFrame
    clusters: ClusterResult
    rules: pd.DataFrame
    n_baskets: int
    net_revenue: float


def run_analysis(
    raw: pd.DataFrame,
    holdout_days: int = 90,
    min_support: float = 0.005,
    min_confidence: float = 0.05,
    seed: int = 0,
) -> AnalysisResult:
    """Run every step of the analysis on a raw order export."""
    sales, returns, cleaning = clean_orders(raw)
    as_of = (sales["invoice_date"].max() + pd.Timedelta(days=1)).normalize()
    scored = score_rfm(rfm_table(sales, returns, as_of))
    holdout = holdout_evaluation(sales, returns, as_of - pd.Timedelta(days=holdout_days), holdout_days)
    transactions = baskets(sales)
    rules = association_rules(transactions, min_support=min_support, min_confidence=min_confidence)
    return AnalysisResult(
        cleaning=cleaning,
        as_of=as_of,
        scored=scored,
        segments=segment_summary(scored),
        concentration=revenue_concentration(scored["monetary"]),
        holdout=holdout,
        clusters=cluster_customers(scored, seed=seed),
        rules=rules,
        n_baskets=len(transactions),
        net_revenue=float(scored["monetary"].sum()),
    )


def summary_dict(result: AnalysisResult) -> dict:
    """Machine-readable headline numbers."""
    seg = result.segments
    top_rules = result.rules[result.rules["actionable"]].head(5)
    return {
        "as_of": result.as_of.date().isoformat(),
        "customers": int(len(result.scored)),
        "orders": int(result.n_baskets),
        "net_revenue": round(result.net_revenue, 2),
        "cleaning": result.cleaning.as_dict(),
        "concentration": {k: round(v, 3) for k, v in result.concentration.items()},
        "segments": {
            name: {
                "customers": int(row.customers),
                "customer_share": round(float(row.customer_share), 3),
                "revenue_share": round(float(row.revenue_share), 3),
                "avg_monetary": round(float(row.avg_monetary), 2),
            }
            for name, row in seg.iterrows()
        },
        "holdout": {
            "cutoff": result.holdout.attrs["cutoff"],
            "horizon_days": result.holdout.attrs["horizon_days"],
            "base_repurchase_rate": round(result.holdout.attrs["base_rate"], 3),
            "by_segment": {
                name: {"repurchase_rate": round(float(r.repurchase_rate), 3), "lift": round(float(r.lift), 2)}
                for name, r in result.holdout.iterrows()
            },
        },
        "clusters": {
            "k": result.clusters.k,
            "silhouette_by_k": {str(k): round(v, 3) for k, v in result.clusters.silhouette_by_k.items()},
            "adjusted_rand_vs_rfm": round(result.clusters.adjusted_rand_vs_rfm, 3),
        },
        "rules": {
            "tested": int(len(result.rules)),
            "significant": int(result.rules["significant"].sum()),
            "actionable": int(result.rules["actionable"].sum()),
            "top": [
                {
                    "rule": f"{r.antecedent} -> {r.consequent}",
                    "lift": round(float(r.lift), 2),
                    "confidence": round(float(r.confidence), 3),
                }
                for r in top_rules.itertuples()
            ],
        },
    }


def write_outputs(result: AnalysisResult, out_dir: Path, figures_dir: Path | None = None) -> list[Path]:
    """Write CSV tables, summary.json and (optionally) the chart PNGs."""
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    scored = result.scored.join(result.clusters.labels)
    for name, frame in {
        "customer_segments.csv": scored,
        "segment_summary.csv": result.segments,
        "holdout_evaluation.csv": result.holdout,
        "cluster_profiles.csv": result.clusters.profiles,
        "association_rules.csv": result.rules,
    }.items():
        frame.to_csv(out_dir / name)
        paths.append(out_dir / name)
    summary_path = out_dir / "summary.json"
    summary_path.write_text(json.dumps(summary_dict(result), indent=2) + "\n", encoding="utf-8")
    paths.append(summary_path)
    if figures_dir is not None:
        x, y = lorenz_curve(result.scored["monetary"])
        paths += [
            charts.segment_shares(result.segments, figures_dir / "1_segment_shares.png"),
            charts.rf_heatmap(result.scored, figures_dir / "2_rf_heatmap.png"),
            charts.holdout_repurchase(result.holdout, figures_dir / "3_holdout_repurchase.png"),
            charts.top_rules(result.rules, figures_dir / "4_association_rules.png"),
            charts.lorenz(x, y, result.concentration["gini"], figures_dir / "5_revenue_concentration.png"),
        ]
    return paths


def format_console(result: AnalysisResult) -> str:
    """Human-readable summary printed by the CLI."""
    c = result.cleaning
    lines = [
        f"Homeware customer segmentation  (as of {result.as_of.date()})",
        "=" * 64,
        f"Raw lines {c.raw_lines:,}: removed {c.duplicate_lines:,} duplicates, "
        f"{c.non_product_lines:,} postage/test, {c.guest_lines:,} guest-checkout lines "
        f"(£{c.guest_revenue:,.0f} unattributable)",
        f"Returns: {c.return_lines:,} lines, £{c.return_value:,.0f} netted off customer revenue"
        f"  | reconciles: {c.reconciles()}",
        f"Customers {len(result.scored):,} | orders {result.n_baskets:,} "
        f"| net revenue £{result.net_revenue:,.0f}",
        f"Top 20% of customers = {result.concentration['top_20_share']:.1%} of revenue "
        f"(Gini {result.concentration['gini']:.2f})",
        "",
        f"{'Segment':<22}{'Customers':>10}{'Cust %':>8}{'Rev %':>8}{'Avg £':>9}",
    ]
    for name, row in result.segments.iterrows():
        lines.append(
            f"{name:<22}{int(row.customers):>10,}{row.customer_share:>8.1%}"
            f"{row.revenue_share:>8.1%}{row.avg_monetary:>9,.0f}"
        )
    h = result.holdout
    lines += [
        "",
        f"Hold-out: segments built at {h.attrs['cutoff']}, next {h.attrs['horizon_days']} days "
        f"(base repurchase {h.attrs['base_rate']:.1%})",
    ]
    for name, row in h.iterrows():
        lines.append(f"  {name:<22}{row.repurchase_rate:>7.1%}  lift {row.lift:>4.2f}x")
    cl = result.clusters
    lines += [
        "",
        f"K-means: k={cl.k} (silhouette "
        + ", ".join(f"k{k}={v:.2f}" for k, v in cl.silhouette_by_k.items())
        + f"), adjusted Rand vs RFM = {cl.adjusted_rand_vs_rfm:.2f}",
    ]
    for k, row in cl.profiles.iterrows():
        lines.append(
            f"  Cluster {k}: {int(row.customers):,} customers, {row.revenue_share:.0%} of revenue, "
            f"avg £{row.avg_monetary:,.0f}, {row.avg_frequency:.1f} orders, "
            f"last order {row.avg_recency_days:.0f} days ago (mostly {row.top_rfm_segment})"
        )
    sig = result.rules[result.rules["significant"]]
    act = result.rules[result.rules["actionable"]]
    lines += [
        "",
        f"Basket rules: {len(result.rules)} tested, {len(sig)} significant after BH correction, "
        f"{len(act)} actionable (beat their simpler sub-rules)",
    ]
    for r in act.head(8).itertuples():
        lines.append(f"  {r.antecedent} -> {r.consequent}: lift {r.lift:.1f}x, confidence {r.confidence:.0%}")
    return "\n".join(lines)
