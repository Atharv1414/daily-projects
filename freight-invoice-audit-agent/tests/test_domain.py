from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from freight_invoice_audit.domain import InvoiceExtraction
from freight_invoice_audit.vat import is_valid_uk_vat, make_uk_vat


def invoice(**overrides):
    base = {
        "invoice_number": "PPE12345",
        "carrier": "Pennine Pallet Express",
        "carrier_vat_number": make_uk_vat("4418207"),
        "invoice_date": "2026-11-30",
        "lines": [
            {
                "shipment_ref": "SHP-400100",
                "service": "PALLET_48",
                "pallets": 1,
                "weight_kg": 400,
                "base_charge": "38.50",
                "fuel_surcharge": "5.29",
                "extras": [{"code": "POD_PAPER", "amount": "3.00"}],
            }
        ],
        "net_total": "46.79",
        "vat_total": "9.36",
        "gross_total": "56.15",
    }
    base.update(overrides)
    return base


@pytest.mark.parametrize("number", ["GB 980 7806 84", "gb980780684"])
def test_known_valid_vat_numbers(number):
    assert is_valid_uk_vat(number)


@pytest.mark.parametrize("number", ["GB980780685", "980780684", "GB98078068", "FR12345678901", ""])
def test_invalid_vat_numbers(number):
    assert not is_valid_uk_vat(number)


@given(st.text(alphabet="0123456789", min_size=7, max_size=7))
def test_generated_vat_numbers_always_pass_and_one_digit_off_fails(seven):
    number = make_uk_vat(seven)
    assert is_valid_uk_vat(number)
    broken = number[:-1] + str((int(number[-1]) + 1) % 10)
    assert not is_valid_uk_vat(
        broken
    )  # a changed check digit moves the sum by 1 or 9: never 0 or -55 mod 97


def test_extraction_accepts_reconciled_invoice():
    parsed = InvoiceExtraction.model_validate(invoice())
    assert parsed.gross_total == Decimal("56.15")
    assert parsed.vat_number_valid


def test_extraction_rejects_totals_that_do_not_add_up():
    with pytest.raises(ValidationError, match="lines add up to 46.79 but net_total is 56.15"):
        InvoiceExtraction.model_validate(invoice(net_total="56.15", vat_total="0.00"))


def test_extraction_rejects_unknown_fields_and_bad_refs():
    with pytest.raises(ValidationError):
        InvoiceExtraction.model_validate(invoice(discount="5.00"))
    bad = invoice()
    bad["lines"][0]["shipment_ref"] = "400100"
    with pytest.raises(ValidationError, match="shipment_ref"):
        InvoiceExtraction.model_validate(bad)


@given(st.lists(st.decimals(min_value=1, max_value=900, places=2), min_size=1, max_size=6))
def test_any_consistent_invoice_validates(bases):
    lines = [
        {
            "shipment_ref": f"SHP-{400100 + i:06d}",
            "service": "PALLET_24",
            "pallets": 1,
            "weight_kg": 300,
            "base_charge": str(b),
            "fuel_surcharge": "0.00",
        }
        for i, b in enumerate(bases)
    ]
    net = sum(bases, Decimal(0))
    vat = (net * Decimal("0.2")).quantize(Decimal("0.01"))
    parsed = InvoiceExtraction.model_validate(
        invoice(lines=lines, net_total=str(net), vat_total=str(vat), gross_total=str(net + vat))
    )
    assert parsed.net_total == net
