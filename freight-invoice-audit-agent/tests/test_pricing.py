from decimal import Decimal

from freight_invoice_audit.domain import Accessorial, FindingType, InvoiceLine, Service
from freight_invoice_audit.pricing import audit_line, expected_charge


def line_for(shipment, exp, **overrides):
    data = {
        "shipment_ref": shipment.ref,
        "service": shipment.service,
        "pallets": shipment.pallets,
        "weight_kg": shipment.weight_kg,
        "base_charge": exp.base,
        "fuel_surcharge": exp.fuel,
        "extras": [{"code": k, "amount": v} for k, v in exp.extras.items()],
    }
    data.update(overrides)
    return InvoiceLine.model_validate(data)


def first_shipment(repo, **filters):
    return next(
        s for s in repo.shipments.values() if all(getattr(s, k) == v for k, v in filters.items())
    )


def test_expected_charge_matches_contract_arithmetic(repo):
    s = first_shipment(repo, pallets=3, tail_lift_booked=False, timed_booked=False)
    card = repo.card(s.carrier)
    exp = expected_charge(s, card)
    heavy = max(0, s.weight_kg - 3000)
    blocks = (heavy + 99) // 100
    assert (
        exp.base
        == card.first_pallet[s.zone][s.service]
        + 2 * card.extra_pallet[s.zone][s.service]
        + card.heavy_per_100kg * blocks
    )
    assert exp.fuel == (exp.base * exp.fuel_percent / 100).quantize(Decimal("0.01"))
    assert Accessorial.TAIL_LIFT not in exp.extras


def test_waiting_time_is_charged_after_a_free_half_hour(repo):
    s = first_shipment(repo, waiting_minutes=60)
    exp = expected_charge(s, repo.card(s.carrier))
    assert exp.extras[Accessorial.WAITING] == Decimal(
        "24.00"
    )  # 30 chargeable minutes = 2 blocks of £12
    s20 = first_shipment(repo, waiting_minutes=20)
    assert Accessorial.WAITING not in expected_charge(s20, repo.card(s20.carrier)).extras


def test_a_correct_line_has_no_findings(repo):
    s = first_shipment(repo, service=Service.PALLET_48)
    card = repo.card(s.carrier)
    assert audit_line(line_for(s, expected_charge(s, card)), s, card, Decimal("1.00")) == []


def test_unbooked_tail_lift_and_inflated_fuel_are_found(repo):
    s = first_shipment(repo, tail_lift_booked=False)
    card = repo.card(s.carrier)
    exp = expected_charge(s, card)
    extras = [{"code": k, "amount": v} for k, v in exp.extras.items()] + [
        {"code": "TAIL_LIFT", "amount": "18.00"}
    ]
    line = line_for(s, exp, fuel_surcharge=exp.fuel + Decimal("4.00"), extras=extras)
    found = {f.type: f.overcharge for f in audit_line(line, s, card, Decimal("1.00"))}
    assert found == {
        FindingType.UNBOOKED_EXTRA: Decimal("18.00"),
        FindingType.FUEL_RATE: Decimal("4.00"),
    }


def test_small_differences_within_tolerance_are_ignored(repo):
    s = first_shipment(repo)
    card = repo.card(s.carrier)
    exp = expected_charge(s, card)
    assert (
        audit_line(
            line_for(s, exp, base_charge=exp.base + Decimal("0.50")), s, card, Decimal("1.00")
        )
        == []
    )


def test_unknown_shipment_is_flagged(repo):
    s = first_shipment(repo)
    card = repo.card(s.carrier)
    line = line_for(s, expected_charge(s, card), shipment_ref="SHP-999999")
    assert audit_line(line, None, card, Decimal("1.00"))[0].type == FindingType.UNKNOWN_SHIPMENT
