import pytest

from app.config import ConfigError, load_settings
from app.llm_client import MockClient, RealClient, build_client


def test_mock_mode_is_on_by_default(monkeypatch):
    monkeypatch.delenv("MOCK_MODE")
    settings = load_settings(env_file=None)
    assert settings.mock_mode is True
    assert settings.mode == "mock"
    assert "MOCK MODE" in settings.describe_mode()
    assert isinstance(build_client(settings), MockClient)


def test_real_mode_without_key_fails_clearly(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "false")
    with pytest.raises(ConfigError, match="ANTHROPIC_API_KEY"):
        load_settings(env_file=None)


def test_real_mode_with_key_uses_real_client(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    settings = load_settings(env_file=None)
    assert settings.mode == "real"
    assert "REAL MODE" in settings.describe_mode()
    assert isinstance(build_client(settings), RealClient)  # built, but never called


def test_gemini_provider_needs_its_own_key(monkeypatch):
    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    with pytest.raises(ConfigError, match="GEMINI_API_KEY"):
        load_settings(env_file=None)


def test_gemini_provider_with_key(monkeypatch):
    from app.gemini_client import GeminiClient

    monkeypatch.setenv("MOCK_MODE", "false")
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "fake-gemini-key")
    settings = load_settings(env_file=None)
    assert settings.provider == "gemini"
    assert "Gemini API" in settings.describe_mode()
    assert isinstance(build_client(settings), GeminiClient)  # built, but never called


def test_unknown_provider_is_rejected(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    with pytest.raises(ConfigError, match="LLM_PROVIDER"):
        load_settings(env_file=None)
