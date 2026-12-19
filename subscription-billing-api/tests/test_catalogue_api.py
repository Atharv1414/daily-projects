from fastapi.testclient import TestClient

from .conftest import make_customer


def test_health_needs_no_key(app):
    resp = TestClient(app).get("/health")
    assert resp.json() == {"status": "ok", "version": "1.0.0"}


def test_missing_or_wrong_api_key_is_401(app):
    anon = TestClient(app)
    assert anon.get("/plans").json()["error"]["code"] == "unauthorized"
    resp = anon.get("/plans", headers={"X-API-Key": "nope"})
    assert resp.status_code == 401


def test_plans_listed_by_price_and_codes_unique(client):
    codes = [p["code"] for p in client.get("/plans").json()]
    assert codes == ["starter", "team", "business", "team-annual"]
    dup = client.post("/plans", json={"code": "team", "name": "x", "amount_pence": 1, "interval": "month"})
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "plan_exists"


def test_validation_errors_use_the_standard_envelope(client):
    resp = client.post(
        "/plans", json={"code": "Bad Code", "name": "x", "amount_pence": -1, "interval": "week"}
    )
    assert resp.status_code == 422
    body = resp.json()["error"]
    assert body["code"] == "validation_error"
    assert {tuple(d["loc"])[-1] for d in body["details"]} == {"code", "amount_pence", "interval"}


def test_customer_email_is_normalised_and_unique(client):
    customer = make_customer(client, country="gb")
    assert customer["email"].islower()
    assert customer["country"] == "GB"
    dup = client.post(
        "/customers",
        json={
            "name": "Dup",
            "email": customer["email"].upper(),
            "country": "GB",
            "payment_method": "pm_card_ok",
        },
    )
    assert dup.status_code == 409


def test_update_payment_method_and_404s(client):
    customer = make_customer(client)
    resp = client.patch(f"/customers/{customer['id']}", json={"payment_method": "pm_card_declined"})
    assert resp.json()["payment_method"] == "pm_card_declined"
    assert client.get(f"/customers/{customer['id']}").status_code == 200
    assert client.get("/customers/999").status_code == 404
    assert client.get("/customers/999/invoices").status_code == 404
    assert client.get("/invoices/999").json()["error"]["code"] == "not_found"
    assert client.get("/subscriptions/999").status_code == 404


def test_non_ascii_api_key_is_401_not_500(app):
    resp = TestClient(app).get("/plans", headers={"X-API-Key": "caf\u00e9".encode("latin-1")})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthorized"
