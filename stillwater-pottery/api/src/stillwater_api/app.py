"""The HTTP layer: thin, and it says what went wrong."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .config import Settings, load_settings
from .contract import Contract, get_contract
from .db import ensure_schema, make_client, seed
from .errors import AuthError, StillwaterError
from .firing import Segment, cone_thresholds, evaluate, suggested_programme, temperature_for_cone
from .models import (
    AssessmentOut,
    BookingIn,
    BookingOut,
    FiringOut,
    KilnLoadRow,
    LayerOut,
    PageOut,
    ScheduleIn,
)
from .service import StudioService

logger = logging.getLogger(__name__)


def _service(request: Request) -> StudioService:
    """The studio service for this request, built on the app's database handle."""
    return StudioService(
        request.app.state.database,
        request.app.state.contract,
        real_server=request.app.state.real_server,
    )


def _rulebook(request: Request) -> Contract:
    return request.app.state.contract


# Module-level aliases: FastAPI resolves string annotations against module globals,
# so these cannot live inside the factory.
Service = Annotated[StudioService, Depends(_service)]
Rules = Annotated[Contract, Depends(_rulebook)]


def create_app(
    *, settings: Settings | None = None, database: Any = None, seed_data: bool = True
) -> FastAPI:
    settings = settings or load_settings()
    contract = get_contract()
    real_server = settings.has_real_mongo

    if database is None:
        client = make_client(settings)
        database = client[settings.database]
    ensure_schema(database, real_server=real_server)
    if seed_data:
        seed(database, contract)

    app = FastAPI(
        title="Stillwater Pottery",
        version="1.0.0",
        summary="Kiln diary, firing planner and glaze library for a community pottery studio",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://localhost:4173"],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Idempotency-Key", "Content-Type", "X-Staff-Key"],
    )
    app.state.settings = settings
    app.state.database = database
    app.state.contract = contract
    app.state.real_server = real_server

    @app.exception_handler(StillwaterError)
    async def studio_error(_: Request, exc: StillwaterError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code, content={"error": exc.code, "detail": str(exc)}
        )

    @app.get("/api/health")
    def health(request: Request) -> dict[str, Any]:
        return {
            "status": "ok",
            "database": "mongodb" if request.app.state.real_server else "mongomock",
            "contract_version": request.app.state.contract.version,
        }

    @app.get("/api/rules")
    def rules(book: Rules) -> dict[str, Any]:
        """The same rulebook the website reads, plus the calibrated cone thresholds."""
        return {
            "version": book.version,
            "studio": book.studio,
            "cones": [
                {
                    "cone": cone.cone,
                    "temperature_c": cone.temperature_c,
                    "use": cone.use,
                    "heatwork": cone_thresholds()[cone.cone],
                }
                for cone in book.cones
            ],
            "kilns": [kiln.__dict__ for kiln in book.kilns],
            "firing_types": list(book.firing_types),
        }

    @app.get("/api/firings", response_model=list[FiringOut])
    def firings(
        studio: Service,
        kiln_id: Annotated[str | None, Query(max_length=32)] = None,
        cone: Annotated[str | None, Query(max_length=4)] = None,
        status: Annotated[str | None, Query(max_length=16)] = "open",
    ) -> list[dict[str, Any]]:
        return studio.firings(kiln_id=kiln_id, cone=cone, status=status)

    @app.post("/api/firings/{firing_id}/bookings", response_model=BookingOut, status_code=201)
    def book(
        firing_id: str,
        booking: BookingIn,
        studio: Service,
        idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    ) -> dict[str, Any]:
        stored, replayed = studio.book(firing_id, booking.model_dump(), idempotency_key)
        return {**stored, "replayed": replayed}

    @app.delete("/api/bookings/{reference}")
    def cancel(reference: str, studio: Service) -> dict[str, Any]:
        booking = studio.cancel(reference)
        return {"cancelled": booking["reference"], "litres_released": booking["litres"]}

    @app.get("/api/glazes", response_model=PageOut)
    def glazes(
        studio: Service,
        request: Request,
        cone: Annotated[str | None, Query(max_length=4)] = None,
        finish: Annotated[str | None, Query(max_length=8)] = None,
        food_safe: bool | None = None,
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int | None, Query(ge=1)] = None,
    ) -> dict[str, Any]:
        settings: Settings = request.app.state.settings
        size = min(limit or settings.page_size, settings.max_page_size)
        items, total = studio.glazes(
            cone=cone, finish=finish, food_safe=food_safe, offset=offset, limit=size
        )
        return {"items": items, "total": total, "offset": offset, "limit": size}

    @app.get("/api/glazes/layer", response_model=LayerOut)
    def layer(
        studio: Service,
        under: Annotated[str, Query(max_length=64)],
        over: Annotated[str, Query(max_length=64)],
        cone: Annotated[str, Query(max_length=4)],
    ) -> dict[str, Any]:
        prediction = studio.layer(under, over, cone)
        return {**prediction.__dict__, "notes": list(prediction.notes)}

    @app.post("/api/schedules/evaluate", response_model=AssessmentOut)
    def evaluate_schedule(schedule: ScheduleIn, book: Rules) -> dict[str, Any]:
        assessment = evaluate(
            [Segment(**segment.model_dump()) for segment in schedule.segments],
            book,
            glaze_firing=schedule.glaze_firing,
        )
        return {
            "peak_c": assessment.peak_c,
            "total_minutes": assessment.total_minutes,
            "total_hours": round(assessment.total_hours, 2),
            "heatwork": assessment.heatwork,
            "cone_equivalent": assessment.cone_equivalent,
            "cone_reached": assessment.cone_reached,
            "cone_margin_c": assessment.cone_margin_c,
            "soak_minutes": assessment.soak_minutes,
            "warnings": [warning.__dict__ for warning in assessment.warnings],
        }

    @app.get("/api/schedules/suggested")
    def suggested(
        book: Rules,
        cone: Annotated[str, Query(max_length=4)] = "6",
        careful: bool = True,
    ) -> dict[str, Any]:
        segments = suggested_programme(book, cone, careful=careful)
        return {
            "cone": cone,
            "segments": [segment.__dict__ for segment in segments],
            "peak_needed_at_150_c_per_hour": temperature_for_cone(book, cone, 150.0),
        }

    @app.get("/api/kiln-load", response_model=list[KilnLoadRow])
    def load(studio: Service) -> list[dict[str, Any]]:
        return studio.kiln_load()

    @app.post("/api/firings/{firing_id}/status")
    def set_status(
        firing_id: str,
        request: Request,
        status: Annotated[str, Query(max_length=16)],
        staff_key: Annotated[str | None, Header(alias="X-Staff-Key")] = None,
    ) -> dict[str, Any]:
        """Staff only: moves a firing along the rota, which closes it to bookings."""
        settings: Settings = request.app.state.settings
        if not settings.staff_key_matches(staff_key):
            raise AuthError("this endpoint needs the studio's staff key")
        allowed = {"open", "loading", "firing", "cooling", "done", "cancelled"}
        if status not in allowed:
            raise AuthError(f"status must be one of {', '.join(sorted(allowed))}")
        result = request.app.state.database["firings"].update_one(
            {"_id": firing_id}, {"$set": {"status": status}}
        )
        return {"firing": firing_id, "status": status, "changed": result.modified_count}

    return app


app = create_app()
