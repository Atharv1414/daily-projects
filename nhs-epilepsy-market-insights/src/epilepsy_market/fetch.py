"""Download antiepileptic prescribing from the NHSBSA English Prescribing Dataset (EPD).

Source: NHS Business Services Authority open data portal, https://opendata.nhsbsa.net
Dataset: "English Prescribing Data (EPD)", one resource per month, every item prescribed in
primary care in England and dispensed in the community. Licence: Open Government Licence v3.0.

For each month the portal's SQL endpoint aggregates BNF section 4.8.1 (control of epilepsy) to
ICB x molecule x brand/generic, so only a few thousand rows cross the network.

    python -m epilepsy_market.fetch --start 202207 --end 202506
"""

from __future__ import annotations

import argparse
import json
import ssl
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

API = "https://opendata.nhsbsa.net/api/3/action/datastore_search_sql"
DEFAULT_OUT = Path(__file__).resolve().parents[2] / "data" / "epd_antiepileptics_icb.csv.gz"

# In the BNF code, characters 10-11 name the product: "AA" is the generic, anything else a brand.
SQL = """
SELECT YEAR_MONTH AS year_month, REGIONAL_OFFICE_NAME AS region, ICB_CODE AS icb_code, ICB_NAME AS icb_name,
       CHEMICAL_SUBSTANCE_BNF_DESCR AS molecule,
       CASE WHEN substr(BNF_CODE, 10, 2) = 'AA' THEN 'generic' ELSE 'brand' END AS product_type,
       sum(ITEMS) AS items, sum(TOTAL_QUANTITY) AS quantity, sum(ACTUAL_COST) AS actual_cost, sum(NIC) AS nic
FROM `{resource}`
WHERE BNF_CHEMICAL_SUBSTANCE LIKE '040801%'
GROUP BY 1, 2, 3, 4, 5, 6
LIMIT 20000
"""


def months(start: int, end: int) -> list[int]:
    out, y, m = [], start // 100, start % 100
    while y * 100 + m <= end:
        out.append(y * 100 + m)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:  # pragma: no cover
        return ssl.create_default_context()


def fetch_month(ym: int, retries: int = 3) -> pd.DataFrame:
    resource = f"EPD_{ym}"
    query = urllib.parse.urlencode({"resource_id": resource, "sql": SQL.format(resource=resource)})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(f"{API}?{query}", timeout=120, context=_context()) as r:
                body = json.load(r)
            if not body.get("success"):
                raise RuntimeError(body.get("error"))
            records = body["result"]["result"]["records"]
            if len(records) >= 20000:
                raise RuntimeError(f"{resource}: row limit reached, results would be incomplete")
            return pd.DataFrame(records)
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    raise AssertionError("unreachable")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--start", type=int, default=202207)
    ap.add_argument("--end", type=int, default=202506)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    frames = []
    for ym in months(args.start, args.end):
        df = fetch_month(ym)
        print(f"{ym}: {len(df):,} rows, {int(df['items'].sum()):,} items", file=sys.stderr)
        frames.append(df)
    data = pd.concat(frames, ignore_index=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    data.to_csv(args.out, index=False)
    print(f"wrote {len(data):,} rows to {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
