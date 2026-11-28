"""Market definition and the metrics a commercial team asks for. Pure pandas, no I/O."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parents[2] / "data" / "epd_antiepileptics_icb.csv.gz"

# BNF 4.8.1 also holds medicines mostly prescribed for other conditions. Gabapentin and pregabalin are
# mainly used for neuropathic pain and anxiety, and clonazepam often for anxiety or panic, so they are
# left out of the epilepsy market. Others (lamotrigine, valproate, topiramate, carbamazepine) also have
# non-epilepsy uses; EPD has no indication field, so they stay in and this is noted as a caveat.
EXCLUDED = ("Gabapentin", "Pregabalin", "Clonazepam")

# Levetiracetam and brivaracetam both act on synaptic vesicle protein 2A (SV2A): the same class, so
# brivaracetam's share of SV2A items shows how far the newer option has replaced the established one.
SV2A = ("Levetiracetam", "Brivaracetam")

# Newer adjunctive options tracked as a segment. Grouping by role, not patent status.
NEWER = ("Brivaracetam", "Cenobamate", "Perampanel", "Lacosamide", "Eslicarbazepine acetate", "Zonisamide")


@dataclass(frozen=True)
class Periods:
    """Three moving annual totals (MAT), named by their last month."""

    end: int  # e.g. 202506

    @property
    def labels(self) -> tuple[str, str, str]:
        y, m = divmod(self.end, 100)
        mon = pd.Timestamp(year=y, month=m, day=1).strftime("%b")
        return (f"MAT {mon} {y - 2}", f"MAT {mon} {y - 1}", f"MAT {mon} {y}")

    def label(self, ym: int) -> str | None:
        end = self.end
        for i, lab in enumerate(reversed(self.labels)):
            hi = end - 100 * i
            lo = hi - 100
            if lo < ym <= hi:
                return lab
        return None


def load(path: Path = DATA) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["year_month"].astype(str), format="%Y%m")
    return df


def epilepsy_market(df: pd.DataFrame) -> pd.DataFrame:
    return df[~df["molecule"].isin(EXCLUDED)].copy()


def with_mat(df: pd.DataFrame, end: int | None = None) -> tuple[pd.DataFrame, Periods]:
    p = Periods(end or int(df["year_month"].max()))
    out = df.assign(mat=df["year_month"].map(p.label))
    return out[out["mat"].notna()], p


def molecule_table(df: pd.DataFrame) -> pd.DataFrame:
    """Items, cost, share and growth per molecule for the three MATs (latest MAT ordered)."""
    m, p = with_mat(df)
    y1, y2, y3 = p.labels
    items = m.pivot_table(index="molecule", columns="mat", values="items", aggfunc="sum").reindex(columns=p.labels)
    cost = m.pivot_table(index="molecule", columns="mat", values="actual_cost", aggfunc="sum").reindex(columns=p.labels)
    items = items.fillna(0)
    cost = cost.fillna(0)
    t = pd.DataFrame(
        {
            f"items {y3}": items[y3],
            f"items {y2}": items[y2],
            "items growth": items[y3] / items[y2].where(items[y2] > 0) - 1,
            "items share": items[y3] / items[y3].sum(),
            "share change (pts)": 100 * (items[y3] / items[y3].sum() - items[y2] / items[y2].sum()),
            f"cost {y3} (£)": cost[y3],
            "cost share": cost[y3] / cost[y3].sum(),
            "cost per item (£)": cost[y3] / items[y3].where(items[y3] > 0),
        }
    )
    return t.sort_values(f"items {y3}", ascending=False)


def monthly(df: pd.DataFrame, by: str = "molecule") -> pd.DataFrame:
    """Monthly items and cost per item for each value of `by`."""
    g = df.groupby(["date", by], as_index=False)[["items", "actual_cost"]].sum()
    g["cost_per_item"] = g["actual_cost"] / g["items"]
    return g


def price_erosion(df: pd.DataFrame, molecules: tuple[str, ...] = NEWER, window: int = 3) -> pd.DataFrame:
    """Cost per item at the start and end of the period (3-month averages), and what the change saves.

    `saving` is what the latest MAT's items would have cost at the starting cost per item, minus what
    they did cost: the effect of lower prices on the NHS bill (and on a brand's revenue).
    """
    m = monthly(df[df["molecule"].isin(molecules)])
    months = sorted(m["date"].unique())
    first, last = months[:window], months[-window:]
    rows = []
    mat, p = with_mat(df[df["molecule"].isin(molecules)])
    latest = mat[mat["mat"] == p.labels[2]].groupby("molecule")[["items", "actual_cost"]].sum()
    for mol, g in m.groupby("molecule"):
        a = g[g["date"].isin(first)]
        b = g[g["date"].isin(last)]
        start = a["actual_cost"].sum() / a["items"].sum()
        end = b["actual_cost"].sum() / b["items"].sum()
        items = latest.loc[mol, "items"] if mol in latest.index else 0
        cost = latest.loc[mol, "actual_cost"] if mol in latest.index else 0
        rows.append(
            {
                "molecule": mol,
                "cost per item, start (£)": start,
                "cost per item, end (£)": end,
                "change": end / start - 1,
                "saving in latest MAT (£)": max(0.0, items * start - cost),
            }
        )
    return pd.DataFrame(rows).set_index("molecule").sort_values("change")


def generic_name_prescribing(df: pd.DataFrame) -> pd.DataFrame:
    """Share of items prescribed by generic name (BNF product code 'AA') per molecule, latest MAT.

    This says how prescribers *wrote* the prescription, not what was dispensed: a molecule still under
    patent can be prescribed generically and dispensed as the brand. Cost per item is the better
    signal of generic competition.
    """
    m, p = with_mat(df)
    latest = m[m["mat"] == p.labels[2]]
    t = latest.pivot_table(index="molecule", columns="product_type", values="items", aggfunc="sum").fillna(0)
    t["generic-name share"] = t.get("generic", 0) / t.sum(axis=1)
    return t.sort_values("generic-name share")


def icb_sv2a(df: pd.DataFrame) -> pd.DataFrame:
    """Brivaracetam's share of SV2A items (levetiracetam + brivaracetam) by ICB: latest and previous MAT."""
    m, p = with_mat(df[df["molecule"].isin(SV2A) & (df["icb_code"] != "-")])
    m = m[m["region"] != "UNIDENTIFIED"]
    _, y2, y3 = p.labels
    t = m.pivot_table(
        index=["icb_code", "icb_name", "region"], columns=["mat", "molecule"], values="items", aggfunc="sum"
    ).fillna(0)
    out = pd.DataFrame(index=t.index)
    for lab, name in ((y2, "previous"), (y3, "latest")):
        briv = t[(lab, "Brivaracetam")]
        lev = t[(lab, "Levetiracetam")]
        out[f"brivaracetam share, {name}"] = briv / (briv + lev)
        out[f"SV2A items, {name}"] = briv + lev
    out["share change (pts)"] = 100 * (out["brivaracetam share, latest"] - out["brivaracetam share, previous"])
    out["brivaracetam items growth"] = t[(y3, "Brivaracetam")] / t[(y2, "Brivaracetam")] - 1
    national = m[m["mat"] == y3].groupby("molecule")["items"].sum()
    nat_share = national["Brivaracetam"] / national.sum()
    out["gap to national (pts)"] = 100 * (out["brivaracetam share, latest"] - nat_share)
    # Items brivaracetam would gain if the ICB reached the national share (a sizing, not a forecast).
    out["items to national share"] = (nat_share - out["brivaracetam share, latest"]).clip(lower=0) * out[
        "SV2A items, latest"
    ]
    out["segment"] = out.apply(_segment, axis=1, nat=nat_share, med=out["share change (pts)"].median())
    return out.reset_index().sort_values("brivaracetam share, latest", ascending=False)


def _segment(row: pd.Series, nat: float, med: float) -> str:
    high = row["brivaracetam share, latest"] >= nat
    fast = row["share change (pts)"] >= med
    return {
        (True, True): "Leading",
        (True, False): "Established, slowing",
        (False, True): "Catching up",
        (False, False): "Under-penetrated",
    }[(high, fast)]


def quality_checks(df: pd.DataFrame) -> list[tuple[str, bool, str]]:
    """Checks a stakeholder can rely on before reading any numbers."""
    months = df["year_month"].nunique()
    expected = pd.period_range(
        pd.Period(str(df["year_month"].min()), "M"), pd.Period(str(df["year_month"].max()), "M"), freq="M"
    )
    icbs = df[df["region"] != "UNIDENTIFIED"].groupby("year_month")["icb_code"].nunique()
    unidentified = df.loc[df["region"] == "UNIDENTIFIED", "items"].sum() / df["items"].sum()
    return [
        ("Every month present", months == len(expected), f"{months} of {len(expected)} months"),
        ("42 ICBs every month", bool((icbs == 42).all()), f"{icbs.min()} to {icbs.max()} ICBs"),
        ("No negative items or costs", bool((df[["items", "actual_cost"]] >= 0).all().all()), "checked"),
        ("Unidentified prescriber items under 1%", unidentified < 0.01, f"{unidentified:.2%} of items"),
        (
            "No duplicate rows",
            not df.duplicated(["year_month", "icb_code", "molecule", "product_type"]).any(),
            "checked",
        ),
    ]
