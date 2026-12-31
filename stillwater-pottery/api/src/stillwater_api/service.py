"""Studio rules that sit above the database and below the HTTP layer.

Everything here is about the rulebook: is this a real member reference, is this glaze
rated for the cone this firing is going to, does the kiln go that hot at all. The
repository enforces capacity; this module enforces sense.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from . import repository
from .contract import Contract
from .errors import ConflictError, NotFoundError, ValidationError
from .glazes import Glaze, LayerPrediction, predict_layer


class StudioService:
    def __init__(self, database: Any, contract: Contract, *, real_server: bool = True) -> None:
        self._db = database
        self._contract = contract
        self._real_server = real_server
        self._member_pattern = re.compile(contract.booking.member_reference_pattern)

    # ---- reading -------------------------------------------------------------

    def firings(
        self, *, kiln_id: str | None = None, cone: str | None = None, status: str | None = "open"
    ) -> list[dict[str, Any]]:
        if kiln_id:
            self._contract.kiln(kiln_id)  # raises ContractError for a made-up kiln
        rows = repository.list_firings(self._db, kiln_id=kiln_id, cone=cone, status=status)
        kilns = {kiln.id: kiln for kiln in self._contract.kilns}
        return [
            {
                "id": row["_id"],
                "kiln_id": row["kiln_id"],
                "kiln_name": (
                    kilns[row["kiln_id"]].name if row["kiln_id"] in kilns else row["kiln_id"]
                ),
                "type": row["type"],
                "cone": row["cone"],
                "status": row["status"],
                "starts_at": row["starts_at"],
                "capacity_litres": float(row["capacity_litres"]),
                "booked_litres": float(row["booked_litres"]),
                "remaining_litres": float(row["remaining_litres"]),
                "bookings": len(row["bookings"]),
            }
            for row in rows
        ]

    def glazes(
        self,
        *,
        cone: str | None = None,
        finish: str | None = None,
        food_safe: bool | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        if cone:
            self._contract.cone(cone)
        if finish and finish not in {"gloss", "satin", "matt"}:
            raise ValidationError("finish must be gloss, satin or matt")
        if offset < 0 or limit <= 0:
            raise ValidationError("offset must not be negative and limit must be positive")
        documents, total = repository.list_glazes(
            self._db, cone=cone, finish=finish, food_safe=food_safe, offset=offset, limit=limit
        )
        return ([_glaze_response(doc) for doc in documents], total)

    def layer(self, under_id: str, over_id: str, cone: str) -> LayerPrediction:
        if under_id == over_id:
            raise ValidationError("choose two different glazes to layer")
        self._contract.cone(cone)
        under = Glaze.from_document(repository.get_glaze(self._db, under_id))
        over = Glaze.from_document(repository.get_glaze(self._db, over_id))
        return predict_layer(under, over, cone)

    def kiln_load(self) -> list[dict[str, Any]]:
        return repository.kiln_load(self._db, real_server=self._real_server)

    # ---- writing -------------------------------------------------------------

    def book(
        self, firing_id: str, request: dict[str, Any], idempotency_key: str
    ) -> tuple[dict[str, Any], bool]:
        """Reserves shelf space. Returns the booking and whether it was a replay."""
        low, high = self._contract.booking.idempotency_key_length
        if not low <= len(idempotency_key) <= high:
            raise ValidationError(f"the Idempotency-Key header must be {low} to {high} characters")
        if not self._member_pattern.match(request["member"]):
            raise ValidationError(
                "a member reference looks like SW-0421; ask at the desk if you have lost yours"
            )
        if request["pieces"] > self._contract.booking.max_pieces:
            raise ValidationError(
                f"at most {self._contract.booking.max_pieces} pieces in one firing"
            )
        if request["litres"] < self._contract.booking.min_litres:
            raise ValidationError(
                f"the smallest booking is {self._contract.booking.min_litres} litre"
            )

        existing = repository.find_receipt(self._db, idempotency_key)
        if existing is not None:
            return (existing["booking"], True)

        firing = repository.get_firing(self._db, firing_id)
        self._check_glazes(firing, request["glaze_ids"])

        booking = {
            "reference": repository.new_reference(),
            "firing_id": firing_id,
            "member": request["member"],
            "litres": float(request["litres"]),
            "pieces": int(request["pieces"]),
            "glaze_ids": list(request["glaze_ids"]),
            "note": request["note"],
            "booked_at": datetime.now(UTC),
        }
        stored = repository.reserve_space(
            self._db,
            firing_id,
            booking,
            max_litres_per_member=self._contract.booking.max_litres_per_member_per_firing,
        )
        repository.store_receipt(self._db, idempotency_key, stored)
        return (stored, False)

    def cancel(self, reference: str) -> dict[str, Any]:
        if not reference.startswith("SF-"):
            raise ValidationError("a booking reference looks like SF-7QK2MD")
        return repository.cancel_booking(self._db, reference)

    # ---- helpers -------------------------------------------------------------

    def _check_glazes(self, firing: dict[str, Any], glaze_ids: list[str]) -> None:
        if firing["type"] == "bisque" and glaze_ids:
            raise ValidationError("a bisque firing takes unglazed work; leave the glazes off")
        cone = firing["cone"]
        for glaze_id in glaze_ids:
            try:
                document = repository.get_glaze(self._db, glaze_id)
            except NotFoundError as exc:
                raise ValidationError(f"no glaze called {glaze_id}") from exc
            if cone not in document.get("cones", []):
                raise ValidationError(
                    f"{document['name']} is not rated for cone {cone}; "
                    f"it matures at cone {', '.join(document['cones'])}"
                )
        kiln = self._contract.kiln(firing["kiln_id"])
        if self._contract.cone_order(cone) > self._contract.cone_order(kiln.max_cone):
            raise ConflictError(
                f"{kiln.name} is only rated to cone {kiln.max_cone}; this firing says cone {cone}"
            )


def _glaze_response(document: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": document["_id"],
        "name": document["name"],
        "base": document["base"],
        "finish": document["finish"],
        "colourant": document["colourant"],
        "cones": list(document["cones"]),
        "opacity": document["opacity"],
        "colour": document["colour"],
        "food_safe": document["food_safe"],
        "notes": document["notes"],
    }
