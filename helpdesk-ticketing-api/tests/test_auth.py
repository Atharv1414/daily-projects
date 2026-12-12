import pytest
from conftest import PASSWORD, auth

from helpdesk_api.config import Settings
from helpdesk_api.security import create_access_token, decode_access_token, hash_password, verify_password


def test_register_login_and_me(client):
    r = client.post(
        "/auth/register",
        json={"email": "New.Person@Corp.co.uk", "name": "New Person", "password": PASSWORD},
    )
    assert r.status_code == 201
    assert r.json()["email"] == "new.person@corp.co.uk" and r.json()["role"] == "requester"
    headers = auth(client, "NEW.PERSON@corp.co.uk")
    assert client.get("/me", headers=headers).json()["name"] == "New Person"


def test_duplicate_email_is_a_conflict(client):
    r = client.post(
        "/auth/register", json={"email": "RITA@corp.co.uk", "name": "Again", "password": "long-enough-1"}
    )
    assert r.status_code == 409 and r.json()["error"]["code"] == "email_taken"


def test_bad_credentials_and_missing_token(client):
    r = client.post("/auth/token", json={"email": "rita@corp.co.uk", "password": "wrong-password"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "invalid_credentials"
    r = client.get("/me")
    assert r.status_code == 401 and r.headers["WWW-Authenticate"] == "Bearer"
    assert client.get("/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401


def test_token_expiry_follows_the_injected_clock(client, rita, clock):
    clock.advance(days=31)
    r = client.get("/me", headers=rita)
    assert r.status_code == 401 and r.json()["error"]["code"] == "token_expired"


def test_role_checks(client, rita, ivy, admin):
    assert client.get("/reports/sla", headers=rita).status_code == 403
    assert client.get("/reports/sla", headers=ivy).status_code == 200
    body = {"email": "nina@corp.co.uk", "name": "Nina", "password": "agent-pass-123", "team": "network"}
    assert client.post("/admin/agents", headers=ivy, json=body).status_code == 403
    r = client.post("/admin/agents", headers=admin, json=body)
    assert r.status_code == 201 and r.json()["team"] == "network"
    bad = {**body, "email": "x@corp.co.uk", "team": "catering"}
    assert client.post("/admin/agents", headers=admin, json=bad).json()["error"]["code"] == "team_required"


def test_validation_errors_use_the_error_envelope(client):
    r = client.post("/auth/register", json={"email": "not-an-email", "name": "", "password": "short"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error" and len(r.json()["error"]["details"]) == 3


def test_password_hashes_are_salted_and_verified():
    a, b = hash_password("s3cret-pass", 1_000), hash_password("s3cret-pass", 1_000)
    assert a != b
    assert verify_password("s3cret-pass", a) and not verify_password("other", a)
    assert not verify_password("s3cret-pass", "garbage") and not verify_password("x", "md5$1$a$b")


def test_tokens_round_trip(clock):
    settings = Settings(jwt_secret="x" * 40)
    token = create_access_token(7, "agent", settings, clock.now())
    assert decode_access_token(token, settings, clock.now()) == 7


def test_server_settings_require_a_real_jwt_secret(monkeypatch):
    monkeypatch.delenv("HELPDESK_JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="HELPDESK_JWT_SECRET"):
        Settings.from_env()
    monkeypatch.setenv("HELPDESK_JWT_SECRET", "too-short")
    with pytest.raises(RuntimeError):
        Settings.from_env()
    monkeypatch.setenv("HELPDESK_JWT_SECRET", "s" * 32)
    monkeypatch.setenv("HELPDESK_TOKEN_TTL_MINUTES", "15")
    settings = Settings.from_env()
    assert settings.jwt_secret == "s" * 32 and settings.token_ttl_minutes == 15


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "version": "1.0.0"}
