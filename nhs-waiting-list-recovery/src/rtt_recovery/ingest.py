"""Download NHS England's monthly Referral to Treatment (RTT) extracts and reduce them to three small tables.

The raw files are about 3.5 MB zipped (85 MB unzipped) a month, one row per provider x commissioner x specialty x
part. The analysis needs much less, so `build_tables` keeps:

* ``provider_month``: one row per month x provider x specialty with the waiting list (incomplete pathways), how
  many waited under 18 weeks, over 52 and over 65 weeks, clock stops (treatments, admitted and not), and new clock
  starts (referrals that joined the list).
* ``national_bins``: England's waiting list by specialty and week of wait (0-1, 1-2, ... 104+), used for the
  medians and the cohort model.
* ``providers``: code, name, integrated care board (ICB) and type for each provider.

Only `fetch` touches the network. The reduced tables live in ``data/`` so everything else runs offline.
"""

from __future__ import annotations

import re
import urllib.request
import zipfile
from pathlib import Path

import pandas as pd

INDEX = "https://www.england.nhs.uk/statistics/statistical-work-areas/rtt-waiting-times/rtt-data-{year}/"
YEARS = ("2024-25", "2025-26", "2026-27")
LINK = re.compile(r"https://[^\"]+Full-CSV-data-file-([A-Z][a-z]{2}\d{2})[^\"]*\.zip")
MONTHS = {m: i for i, m in enumerate(("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec").split(), start=1)}

PARTS = {
    "Part_1A": "stops_admitted",
    "Part_1B": "stops_non_admitted",
    "Part_2": "waiting",
    "Part_3": "new_periods",
}
TOTAL_TF = "C_999"


def month_of(tag: str) -> str:
    """'Sep26' -> '2026-09'."""
    return f"20{tag[3:]}-{MONTHS[tag[:3]]:02d}"


def links(html: str) -> dict[str, str]:
    """Month -> zip link, from an NHS England statistics page."""
    return {month_of(m.group(1)): m.group(0) for m in LINK.finditer(html)}


def fetch(raw_dir: Path) -> list[Path]:
    """Download every monthly extract not already in raw_dir."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    found: dict[str, str] = {}
    for year in YEARS:
        with urllib.request.urlopen(INDEX.format(year=year), timeout=60) as r:
            found.update(links(r.read().decode("utf-8", "replace")))
    paths = []
    for month, url in sorted(found.items()):
        path = raw_dir / f"{month}.zip"
        if not path.exists():
            with urllib.request.urlopen(url, timeout=120) as r:
                path.write_bytes(r.read())
        paths.append(path)
    return paths


def week_columns(columns) -> list[str]:
    return [c for c in columns if c.startswith("Gt ") and "Weeks SUM" in c]


def lower_week(col: str) -> int:
    """'Gt 17 To 18 Weeks SUM 1' -> 17; 'Gt 104 Weeks SUM 1' -> 104."""
    return int(col.split()[1])


def read_month(path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        df = pd.read_csv(z.open(name), low_memory=False).copy()
    df["month"] = pd.to_datetime(df["Period"].str.replace("RTT-", "", regex=False), format="%B-%Y").dt.strftime("%Y-%m")
    return df


def reduce_month(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """One raw month -> (provider_month rows, national_bins rows, providers rows)."""
    weeks = week_columns(df.columns)
    under18 = [c for c in weeks if lower_week(c) < 18]
    over52 = [c for c in weeks if lower_week(c) >= 52]
    over65 = [c for c in weeks if lower_week(c) >= 65]
    keys = ["month", "Provider Org Code", "Treatment Function Code"]
    df = df[df["RTT Part Type"].isin(PARTS)].copy()
    # Incomplete pathways and new periods fill "Total All"; completed pathways fill "Total" too. "Total All" adds the
    # small number with an unknown clock start, which is how NHS England counts the waiting list.
    df["n"] = df["Total All"].fillna(0)

    flows = df.pivot_table(index=keys, columns="RTT Part Type", values="n", aggfunc="sum", fill_value=0)
    flows = flows.rename(columns=PARTS).reindex(columns=list(PARTS.values()), fill_value=0)

    inc = df[df["RTT Part Type"] == "Part_2"]
    w = inc.groupby(keys)[weeks].sum()
    flows["under_18"] = w[under18].sum(axis=1)
    flows["over_52"] = w[over52].sum(axis=1)
    flows["over_65"] = w[over65].sum(axis=1)
    flows = flows.fillna(0).astype("int64").reset_index()
    flows.columns = ["month", "provider", "specialty", *flows.columns[3:]]

    bins = inc.groupby(["month", "Treatment Function Code"])[weeks].sum()
    bins.columns = [lower_week(c) for c in weeks]
    bins = bins.stack().rename("pathways").reset_index()
    bins.columns = ["month", "specialty", "week", "pathways"]
    bins["pathways"] = bins["pathways"].astype("int64")

    prov = df[["Provider Org Code", "Provider Org Name", "Provider Parent Org Code", "Provider Parent Name"]]
    prov = prov.drop_duplicates("Provider Org Code")
    prov.columns = ["provider", "name", "icb_code", "icb"]
    return flows, bins, prov


SPECIALTY_NAMES_FIX = {"Total": "All specialties"}


def specialty_names(df: pd.DataFrame) -> dict[str, str]:
    names = df[["Treatment Function Code", "Treatment Function Name"]].drop_duplicates()
    out = {}
    for code, name in names.itertuples(index=False):
        name = SPECIALTY_NAMES_FIX.get(name, name)
        out[code] = re.sub(r" Service$", "", name)
    return out


SMALL = {"And", "Of", "The", "For", "In", "On", "At", "Upon"}
UPPER = {"Nhs": "NHS", "Uk": "UK", "Bmi": "BMI", "Ltd": "Ltd", "Llp": "LLP", "Gp": "GP", "Ent": "ENT"}


def nice(name: str) -> str:
    """'GUY'S AND ST THOMAS' NHS FOUNDATION TRUST' -> "Guy's and St Thomas' NHS Foundation Trust"."""
    words = [w.capitalize() for w in str(name).split()]
    words = [UPPER.get(w, w.lower() if (i and w in SMALL) else w) for i, w in enumerate(words)]
    return " ".join(words)


def provider_type(code: str) -> str:
    """NHS trusts have codes starting with R; independent-sector providers start with N or 8 or are others."""
    return "NHS trust" if code.startswith("R") else "Independent sector"


def build_tables(raw_paths: list[Path], out_dir: Path) -> dict[str, pd.DataFrame]:
    flows, bins, provs, names = [], [], [], {}
    for path in sorted(raw_paths):
        df = read_month(path)
        f, b, p = reduce_month(df)
        flows.append(f)
        bins.append(b)
        p["month"] = df["month"].iloc[0]
        provs.append(p)
        names.update(specialty_names(df))
    provider_month = pd.concat(flows, ignore_index=True).sort_values(["month", "provider", "specialty"])
    national_bins = pd.concat(bins, ignore_index=True).sort_values(["month", "specialty", "week"])
    # Latest name and ICB for each provider: names and ICBs changed when ICBs merged in 2026.
    providers = pd.concat(provs).sort_values("month").drop_duplicates("provider", keep="last").drop(columns="month")
    providers["type"] = providers["provider"].map(provider_type)
    providers["icb"] = providers["icb"].str.replace(r"^NHS | INTEGRATED CARE BOARD$", "", regex=True).map(nice)
    providers["name"] = providers["name"].map(nice)
    specialties = pd.DataFrame(sorted(names.items()), columns=["specialty", "name"])

    out_dir.mkdir(parents=True, exist_ok=True)
    provider_month.to_csv(out_dir / "provider_month.csv.gz", index=False)
    national_bins.to_csv(out_dir / "national_bins.csv.gz", index=False)
    providers.sort_values("provider").to_csv(out_dir / "providers.csv", index=False)
    specialties.to_csv(out_dir / "specialties.csv", index=False)
    return {
        "provider_month": provider_month,
        "national_bins": national_bins,
        "providers": providers,
        "specialties": specialties,
    }
