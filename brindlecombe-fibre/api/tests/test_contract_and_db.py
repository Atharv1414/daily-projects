import json

from sqlalchemy import inspect, select

from brindlecombe_fibre.contract import CONTRACT_PATH, build_contract, render
from brindlecombe_fibre.db import MIGRATIONS, migrate, schema_migrations


def test_contract_file_is_up_to_date():
    assert CONTRACT_PATH.exists(), "run `brindlecombe contract`"
    assert CONTRACT_PATH.read_text(encoding="utf-8") == render(build_contract()), (
        "contract.json is stale: run `brindlecombe contract`"
    )


def test_contract_demo_pledge_triggers_station_hill():
    data = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    r = data["responses"]
    assert r["pledge_created"]["triggered_build"]["area"] == "BC-03"
    assert r["pledge_duplicate"]["error"] == "already_pledged"
    assert r["area_station_hill_after"]["status"] == "confirmed"


def test_migrations_are_recorded_and_rerunnable(engine):
    assert migrate(engine) == []
    with engine.connect() as conn:
        versions = conn.execute(select(schema_migrations.c.version)).scalars().all()
    assert sorted(versions) == [m[0] for m in MIGRATIONS]
    indexes = {ix["name"] for ix in inspect(engine).get_indexes("pledges")}
    assert "ix_pledges_area_day" in indexes
