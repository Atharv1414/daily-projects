"""ashgrove: serve the API, price a design file, or re-record the shared contract."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .config import Settings
from .db import make_engine, migrate
from .design import Design
from .errors import DesignInvalid
from .pricing import price


def _pounds(pence: int) -> str:
    return f"£{pence / 100:,.2f}"


def cmd_price(path: str) -> int:
    design = Design.model_validate(json.loads(Path(path).read_text()))
    try:
        result = price(design)
    except DesignInvalid as exc:
        for p in exc.problems:
            print(f"  ✗ {p.field}: {p.message}")
        return 1
    for b in result["nesting"]["blanks"]:
        cut = ", ".join(f"{p['name']} {p['length']}" for p in b["pieces"])
        print(f"  blank {b['length']} x {b['width']}: {cut} (offcut {b['offcut']} mm)")
    print(f"  waste {result['nesting']['waste_permille'] / 10:.1f}%")
    for line in result["lines"]:
        print(f"  {line['label']:<58} {_pounds(line['pence']):>10}")
    print(f"  {'VAT':<58} {_pounds(result['vat_pence']):>10}")
    print(f"  {'Total':<58} {_pounds(result['total_pence']):>10}")
    print(f"  workshop time {result['workshop_hours_tenths'] / 10:g} h")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ashgrove")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the API with seeded demo data")
    serve.add_argument("--port", type=int, default=8000)
    p = sub.add_parser("price", help="price a design JSON file")
    p.add_argument("file")
    sub.add_parser("export-contract", help="re-record contract/contract.json")
    sub.add_parser("migrate", help="apply database migrations")
    args = parser.parse_args(argv)

    if args.command == "price":
        return cmd_price(args.file)
    if args.command == "export-contract":
        from .contract import CONTRACT, record_contract

        record_contract()
        print(f"wrote {CONTRACT}")
        return 0
    settings = Settings.from_env()
    if args.command == "migrate":
        applied = migrate(make_engine(settings.database_url))
        print(f"applied migrations: {applied or 'none'}")
        return 0
    import uvicorn

    from .app import create_app
    from .seed import seed

    engine = make_engine(settings.database_url)
    app = create_app(settings, engine)
    from sqlalchemy import func, select

    from .db import workshop_weeks

    with engine.connect() as conn:
        empty = conn.execute(select(func.count()).select_from(workshop_weeks)).scalar_one() == 0
    if empty:
        seed(engine, settings, settings.today or date.today())
    uvicorn.run(app, host="127.0.0.1", port=args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
