"""Shared test setup. Every test runs in MOCK mode with known test secrets,
whatever is in your own .env file."""

import json
from pathlib import Path

import pytest

from app.config import PROJECT_ROOT, Settings

TEST_TOKEN = "test-bearer-token"
TEST_SECRET = "test-hmac-secret"


@pytest.fixture(autouse=True)
def mock_env(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "true")
    monkeypatch.setenv("WEBHOOK_BEARER_TOKEN", TEST_TOKEN)
    monkeypatch.setenv("WEBHOOK_HMAC_SECRET", TEST_SECRET)
    for name in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY", "LLM_PROVIDER", "DEMO_UI_ENABLED"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        mock_mode=True,
        anthropic_api_key=None,
        model_name="claude-sonnet-5-5",
        webhook_bearer_token=TEST_TOKEN,
        webhook_hmac_secret=TEST_SECRET,
    )


def read_sample(name: str) -> str:
    return (PROJECT_ROOT / "samples" / name).read_text()


def fixture_email(mock_name: str) -> str:
    """The email text stored inside a test-only mock file."""
    return json.loads((PROJECT_ROOT / "mock_responses" / f"{mock_name}.json").read_text())["email_text"]


SAMPLES_DIR: Path = PROJECT_ROOT / "samples"
