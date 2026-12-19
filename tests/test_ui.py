"""The browser page and its two API routes."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.webhook import app, get_settings
from tests.conftest import read_sample


@pytest.fixture
def make_client(settings):
    def _make(**changes):
        app.dependency_overrides[get_settings] = lambda: replace(settings, **changes)
        return TestClient(app)

    yield _make
    app.dependency_overrides.clear()


def test_page_is_served(make_client):
    response = make_client().get("/")
    assert response.status_code == 200
    assert "Travel Enquiry Assistant" in response.text


def test_options_list_providers_and_samples(make_client):
    data = make_client(gemini_api_key="fake-key").get("/api/options").json()
    assert data["default_provider"] == "mock"
    assert {p["name"]: p["available"] for p in data["providers"]} == {
        "mock": True,
        "anthropic": False,  # no key in the test settings
        "gemini": True,
    }
    assert len(data["samples"]) == 5


def test_parse_in_mock_mode(make_client):
    body = {"email_text": read_sample("04_group_ski.txt"), "provider": "mock"}
    data = make_client().post("/api/parse", json=body).json()
    assert data["provider"] == "mock"
    assert [c["name"] for c in data["tool_calls"]].count("lookup_airport") == 2
    assert [m["field"] for m in data["record"]["missing_info"]] == ["travellers", "budget"]


def test_parse_with_provider_that_has_no_key(make_client):
    body = {"email_text": "hello", "provider": "anthropic"}
    response = make_client().post("/api/parse", json=body)
    assert response.status_code == 400
    assert "ANTHROPIC_API_KEY" in response.json()["detail"]


def test_own_text_in_mock_mode_explains_what_to_do(make_client):
    body = {"email_text": "A new enquiry", "provider": "mock"}
    response = make_client().post("/api/parse", json=body)
    assert response.status_code == 422
    assert "MOCK_MODE=false" in response.json()["detail"]


def test_demo_ui_can_be_switched_off(make_client):
    client = make_client(demo_ui_enabled=False)
    assert client.get("/").status_code == 404
    assert client.post("/api/parse", json={"email_text": "x"}).status_code == 404
