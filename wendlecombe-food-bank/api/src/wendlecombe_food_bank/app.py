"""FastAPI application factory and routes. Everything lives under /api.

No `from __future__ import annotations` here: FastAPI must see the real dependency
objects in the locally defined `Annotated` aliases, not strings."""

import hashlib
import hmac
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Header, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from pymongo.database import Database

from . import errors, observability
from .analytics import weekly_stats
from .catalogue import CATEGORIES, ITEMS, Category
from .config import Settings
from .db import connect, prepare
from .errors import Forbidden, Unauthorised
from .inventory import Inventory
from .models import (
    BatchPage,
    DonationIn,
    DonationReceipt,
    Parcel,
    ParcelPlan,
    ParcelRequest,
    Shelf,
    Stats,
    Voucher,
)
from .parcels import ParcelService

ParcelId = Annotated[str, Path(pattern=r"^P\d{5}$")]
VoucherCode = Annotated[str, Path(pattern=r"^WFB-[A-Z0-9]{4}-[A-Z0-9]{4}$")]


def create_app(settings: Settings | None = None, db: Database | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    observability.configure_logging(settings.log_level)
    database = db if db is not None else connect(settings)
    prepare(database, settings)
    inventory = Inventory(database)
    parcels = ParcelService(
        database, settings.redemptions_before_review, settings.review_window_days
    )
    token_roles = {hashlib.sha256(t.encode()).digest(): r for t, r in settings.roles().items()}

    app = FastAPI(
        title="Wendlecombe Food Bank API",
        version="1.0.0",
        description="Stock, referral vouchers and emergency parcels for an invented food "
        "bank. All data is synthetic.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST"],
        allow_headers=["authorization", "content-type", "idempotency-key"],
    )
    errors.install(app)
    observability.install(app)
    app.state.settings = settings
    app.state.db = database

    def role(authorization: Annotated[str | None, Header()] = None) -> str:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise Unauthorised("sign in with your volunteer token")
        digest = hashlib.sha256(authorization[7:].strip().encode()).digest()
        for known, name in token_roles.items():
            if hmac.compare_digest(known, digest):
                return name
        raise Unauthorised("that token is not recognised")

    def coordinator(r: Annotated[str, Depends(role)]) -> str:
        if r != "coordinator":
            raise Forbidden("this needs a coordinator token")
        return r

    Role = Annotated[str, Depends(role)]
    today = settings.current_date
    api = APIRouter(prefix="/api")

    @api.get("/health")
    def health() -> dict[str, Any]:
        database.command("ping")
        return {"status": "ok", "as_of": today().isoformat()}

    @api.get("/whoami")
    def whoami(r: Role) -> dict[str, str]:
        return {"role": r}

    @api.get("/catalogue")
    def catalogue() -> dict[str, Any]:
        return {
            "categories": [
                {"category": c.value, "label": i.label, "grace_days": i.grace_days}
                for c, i in CATEGORIES.items()
            ],
            "items": [
                {"sku": i.sku, "name": i.name, "category": i.category.value, "grams": i.grams}
                for i in ITEMS
            ],
        }

    @api.get("/shelf", response_model=Shelf)
    def shelf() -> Shelf:
        return inventory.shelf(today())

    @api.get("/stats", response_model=Stats)
    def stats(weeks: Annotated[int, Query(ge=4, le=26)] = 12) -> Stats:
        return weekly_stats(database, today(), weeks)

    @api.post("/donations", response_model=DonationReceipt, status_code=201)
    def donate(
        payload: DonationIn,
        _: Role,
        idempotency_key: Annotated[
            str | None, Header(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
        ] = None,
    ) -> DonationReceipt:
        if len(payload.lines) > settings.max_donation_lines:
            raise errors.FoodBankError(
                f"split donations of more than {settings.max_donation_lines} lines"
            )
        return inventory.receive(payload, today(), idempotency_key)

    @api.get("/stock", response_model=BatchPage)
    def stock(
        _: Role,
        category: Category | None = None,
        expiring_within_days: Annotated[int | None, Query(ge=0, le=365)] = None,
        page: Annotated[int, Query(ge=1, le=1000)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 25,
    ) -> BatchPage:
        return inventory.batches(today(), category, expiring_within_days, page, page_size)

    @api.post("/stock/write-offs")
    def write_offs(_: Annotated[str, Depends(coordinator)]) -> dict[str, int]:
        return {"written_off_batches": inventory.write_off_expired(today())}

    @api.get("/vouchers/awaiting", response_model=list[Voucher])
    def awaiting(_: Role) -> list[Voucher]:
        return parcels.awaiting_collection(today())

    @api.get("/vouchers/{code}", response_model=Voucher)
    def voucher(code: VoucherCode, _: Role) -> Voucher:
        return parcels.voucher(code, today())

    @api.post("/parcels/plan", response_model=ParcelPlan)
    def plan(request: ParcelRequest, r: Role) -> ParcelPlan:
        return parcels.plan(request, inventory.snapshot(today()), r, today())

    @api.post("/parcels", response_model=Parcel, status_code=201)
    def pack(request: ParcelRequest, r: Role) -> Parcel:
        return parcels.pack(request, r, today())

    @api.get("/parcels/{parcel_id}", response_model=Parcel)
    def parcel(parcel_id: ParcelId, _: Role) -> Parcel:
        return parcels.get(parcel_id)

    @api.post("/parcels/{parcel_id}/collect", response_model=Parcel)
    def collect(parcel_id: ParcelId, _: Role) -> Parcel:
        return parcels.collect(parcel_id, today())

    @api.post("/parcels/{parcel_id}/cancel", response_model=Parcel)
    def cancel(parcel_id: ParcelId, _: Role) -> Parcel:
        return parcels.cancel(parcel_id, today())

    app.include_router(api)
    return app
