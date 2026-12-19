from subscription_billing.gateway import FakeGateway
from subscription_billing.webhooks import sign, verify


def test_signature_round_trip_and_tamper_detection():
    header = sign("whsec_x", 7, '{"invoice": "INV-2026-000001"}')
    assert header.startswith("t=7,v1=")
    assert verify("whsec_x", '{"invoice": "INV-2026-000001"}', header)
    assert not verify("whsec_x", '{"invoice": "INV-2026-000002"}', header)
    assert not verify("other-secret", '{"invoice": "INV-2026-000001"}', header)


def test_malformed_signature_headers_are_rejected():
    assert not verify("s", "{}", "")
    assert not verify("s", "{}", "t=abc,v1=00")
    assert not verify("s", "{}", "v1=00")


def test_fake_gateway_cards():
    gw = FakeGateway()
    assert gw.charge("pm_card_ok", 100, "r", 1).succeeded
    assert gw.charge("pm_card_declined", 100, "r", 5).decline_code == "card_declined"
    assert [gw.charge("pm_card_insufficient_funds", 100, "r", n).succeeded for n in (1, 2, 3)] == [
        False,
        False,
        True,
    ]
    assert gw.charge("pm_unknown", 100, "r", 1).decline_code == "invalid_payment_method"
    assert len(gw.charges) == 6
