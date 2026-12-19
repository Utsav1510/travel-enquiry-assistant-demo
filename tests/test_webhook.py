"""POST /webhook/enquiry: the happy path and every way auth can fail."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from app.security import compute_signature
from app.webhook import app, get_settings
from tests.conftest import TEST_SECRET, TEST_TOKEN, fixture_email, read_sample

URL = "/webhook/enquiry"


@pytest.fixture
def client(settings):
    app.dependency_overrides[get_settings] = lambda: settings
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_body(email_text: str | None = None) -> bytes:
    return json.dumps({"email_text": email_text or read_sample("02_business_multicity.txt")}).encode()


def signed_headers(body: bytes, *, token=TEST_TOKEN, secret=TEST_SECRET, timestamp=None) -> dict:
    ts = str(int(time.time()) if timestamp is None else timestamp)
    return {
        "Authorization": f"Bearer {token}",
        "X-Timestamp": ts,
        "X-Signature": compute_signature(secret, ts, body),
        "Content-Type": "application/json",
    }


def test_valid_request_returns_booking_record(client):
    body = make_body()
    response = client.post(URL, content=body, headers=signed_headers(body))

    assert response.status_code == 200
    data = response.json()
    assert data["mode"] == "mock"
    assert [s["iata_code"] for s in data["record"]["route"]] == ["FRA", "SIN", "SYD", "FRA"]
    assert "budget" in data["reply_draft"]


def test_health_shows_mode(client):
    assert client.get("/health").json() == {"status": "ok", "mode": "mock"}


# ---- bearer token failures -------------------------------------------------


def test_missing_authorization_header(client):
    body = make_body()
    headers = signed_headers(body)
    del headers["Authorization"]
    response = client.post(URL, content=body, headers=headers)
    assert response.status_code == 401
    assert "Missing Authorization" in response.json()["detail"]


def test_wrong_auth_scheme(client):
    body = make_body()
    headers = {**signed_headers(body), "Authorization": f"Basic {TEST_TOKEN}"}
    assert client.post(URL, content=body, headers=headers).status_code == 401


def test_empty_bearer_token(client):
    body = make_body()
    headers = {**signed_headers(body), "Authorization": "Bearer "}
    assert client.post(URL, content=body, headers=headers).status_code == 401


def test_wrong_bearer_token(client):
    body = make_body()
    response = client.post(URL, content=body, headers=signed_headers(body, token="wrong-token"))
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid bearer token"


# ---- signature and timestamp failures ---------------------------------------


def test_missing_signature(client):
    body = make_body()
    headers = signed_headers(body)
    del headers["X-Signature"]
    response = client.post(URL, content=body, headers=headers)
    assert response.status_code == 401
    assert "X-Signature" in response.json()["detail"]


def test_signature_with_wrong_secret(client):
    body = make_body()
    response = client.post(URL, content=body, headers=signed_headers(body, secret="wrong-secret"))
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid signature"


def test_tampered_body(client):
    body = make_body()
    headers = signed_headers(body)
    tampered = make_body(read_sample("01_family_tokyo.txt"))
    response = client.post(URL, content=tampered, headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid signature"


def test_missing_timestamp(client):
    body = make_body()
    headers = signed_headers(body)
    del headers["X-Timestamp"]
    response = client.post(URL, content=body, headers=headers)
    assert response.status_code == 401
    assert "X-Timestamp" in response.json()["detail"]


def test_non_numeric_timestamp(client):
    body = make_body()
    headers = {**signed_headers(body), "X-Timestamp": "yesterday"}
    assert client.post(URL, content=body, headers=headers).status_code == 401


def test_timestamp_older_than_five_minutes(client):
    body = make_body()
    old = int(time.time()) - 301  # correctly signed, but too old
    response = client.post(URL, content=body, headers=signed_headers(body, timestamp=old))
    assert response.status_code == 401
    assert "too old" in response.json()["detail"]


def test_timestamp_in_the_future(client):
    body = make_body()
    future = int(time.time()) + 301
    response = client.post(URL, content=body, headers=signed_headers(body, timestamp=future))
    assert response.status_code == 401


# ---- authenticated, but the body or the agent fails -------------------------


def test_authenticated_but_invalid_json_body(client):
    body = b"not json"
    response = client.post(URL, content=body, headers=signed_headers(body))
    assert response.status_code == 422


def test_authenticated_but_agent_fails_validation_twice(client):
    body = make_body(fixture_email("test_retry_fails"))
    response = client.post(URL, content=body, headers=signed_headers(body))
    assert response.status_code == 422
    assert "failed validation twice" in response.json()["detail"]
