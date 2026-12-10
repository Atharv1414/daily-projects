"""Command line: run the API, print a family tree, or record the contract for the website."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import DEMO_LIBRARIAN_CARD, DEMO_MEMBER_CARD, DEMO_NEW_CARD, Settings
from .science import crossing_risk, seeds_to_sow

CONTRACT = Path(__file__).resolve().parents[3] / "contract" / "examples.json"


def print_tree(slug: str) -> None:
    from .catalogue import Catalogue
    from .db import connect, prepare

    settings = Settings.from_env()
    db = connect(settings)
    prepare(db, settings)
    variety = Catalogue(db, settings.current_date()).get(slug)
    tree = variety["tree"]
    print(
        f"{variety['name']}: {len(tree['batches'])} batches, {tree['generations']} generations, "
        f"{tree['gardens']} gardens, {variety['packets']} packets on the shelf"
    )
    children: dict[str | None, list[dict]] = {}
    for node in tree["batches"]:
        children.setdefault(node["parent"], []).append(node)

    def show(parent: str | None, depth: int) -> None:
        for node in children.get(parent, []):
            mark = "*" if node["living"] else " "
            print(
                f"{mark} {'  ' * depth}{node['id']:<8} {node['harvested'][:4]}  {node['garden']}"
                f"  {node['status']}, {node['packets']} packets"
            )
            show(node["id"], depth + 1)

    show(None, 0)


def record_contract() -> dict:
    """Real responses from a freshly seeded API. Both test suites replay them."""
    from fastapi.testclient import TestClient

    from .app import create_app

    client = TestClient(create_app(Settings(log_level="ERROR")))
    member = {"Authorization": f"Bearer {DEMO_MEMBER_CARD}"}
    desk = {"Authorization": f"Bearer {DEMO_LIBRARIAN_CARD}"}

    def get(path: str, headers: dict | None = None) -> dict:
        response = client.get(f"/api{path}", headers=headers)
        assert response.status_code == 200, (path, response.text)
        return response.json()

    varieties = get("/varieties")
    examples = {"/stats": get("/stats"), "/varieties": varieties}
    for item in varieties:
        examples[f"/varieties/{item['slug']}"] = get(f"/varieties/{item['slug']}")
    me = get("/me", member)
    contract = {
        "cards": {
            "member": DEMO_MEMBER_CARD,
            "new": DEMO_NEW_CARD,
            "librarian": DEMO_LIBRARIAN_CARD,
        },
        "examples": examples,
        "me": me,
        "new_me": get("/me", {"Authorization": f"Bearer {DEMO_NEW_CARD}"}),
        "librarian_me": get("/me", desk),
        "waiting": get("/desk/waiting", desk),
    }
    order = {"varieties": ["captain-teal", "lamplighter"]}
    answer = client.post("/api/loans", json=order, headers=member)
    contract["loan"] = {"request": order, "status": answer.status_code, "response": answer.json()}
    too_many = {"varieties": [v["slug"] for v in varieties if not v["at_risk"]][:5]}
    answer = client.post("/api/loans", json=too_many, headers=member)
    contract["over_allowance"] = {
        "request": too_many,
        "status": answer.status_code,
        "response": answer.json(),
    }
    loan = next(x for x in me["loans"] if not all(line["returned"] for line in x["lines"]))
    old = next(x for x in me["loans"] if x["season"] < me["allowance"]["season"])
    assert loan
    returns = {
        "true": {"variety": "magpie-nell", "packets": 6, "plants": 8},
        "crossed": {"variety": "painted-drum", "packets": 4, "plants": 12, "nearest_m": 60},
    }
    for name, body in returns.items():
        answer = client.post(f"/api/loans/{old['id']}/returns", json=body, headers=member)
        contract[f"return_{name}"] = {
            "loan": old["id"],
            "request": body,
            "status": answer.status_code,
            "response": answer.json(),
        }
    # Random ids would make every recording different.
    text = json.dumps(contract)
    for found, fixed in (
        (contract["loan"]["response"]["loan"]["id"], "L2027-EXAMPLE1"),
        (contract["return_true"]["response"]["id"], "B2027-EXAMPLE1"),
        (contract["return_crossed"]["response"]["id"], "B2027-EXAMPLE2"),
    ):
        text = text.replace(found, fixed)
    contract = json.loads(text)
    contract["sowing"] = [
        {"plants": n, "germination": g, "seeds": seeds_to_sow(n, g)}
        for n in (1, 4, 10, 25)
        for g in (0.95, 0.8, 0.55, 0.3, 0.05)
    ]
    cases = [
        ("self", 5, 6, 8, None, False),
        ("self", 5, 6, 8, 2, False),
        ("self", 5, 6, 2, None, False),
        ("insect", 500, 12, 12, 60, False),
        ("insect", 500, 12, 12, 300, False),
        ("insect", 500, 12, 12, 60, True),
        ("insect", 500, 12, 1, 60, True),
        ("wind", 1000, 16, 4, 499, False),
        ("wind", 1000, 16, 16, 1000, False),
    ]
    contract["crossing"] = []
    for pollination, isolation, minimum, plants, nearest, protected in cases:
        rule = {"pollination": pollination, "isolation_m": isolation, "min_plants": minimum}
        seed = {"plants": plants, "nearest_m": nearest, "protected": protected}
        verdict = crossing_risk(**rule, **seed)
        contract["crossing"].append(
            {"rule": rule, "seed": seed, "level": verdict.level, "reasons": list(verdict.reasons)}
        )
    return contract


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="haverseed", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="run the API")
    serve.add_argument("--port", type=int, default=8000)
    tree = commands.add_parser("tree", help="print the family tree of a variety")
    tree.add_argument("variety")
    commands.add_parser("export-contract", help="record contract/examples.json")
    args = parser.parse_args(argv)
    if args.command == "serve":
        import uvicorn

        uvicorn.run("haverseed_library.app:create_app", factory=True, port=args.port)
    elif args.command == "tree":
        print_tree(args.variety)
    else:
        text = json.dumps(record_contract(), indent=1, ensure_ascii=False)
        CONTRACT.write_text(text + "\n")
        print(f"wrote {CONTRACT.name} ({len(text) // 1024} KB)")
