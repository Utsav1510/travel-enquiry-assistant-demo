"""Settings, read from environment variables (and the .env file if there is one).

MOCK_MODE is ON unless it is explicitly set to false. In mock mode no API key is needed.
With MOCK_MODE=false, LLM_PROVIDER picks the real API: "anthropic" (default) or "gemini".
The chosen provider's key is required, and we fail fast if it is missing.
"""

import logging
import os
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5-5"
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
PROVIDERS = ("mock", "anthropic", "gemini")

logger = logging.getLogger(__name__)


class ConfigError(Exception):
    """Raised when the settings cannot work (e.g. real mode without an API key)."""


@dataclass(frozen=True)
class Settings:
    mock_mode: bool
    anthropic_api_key: str | None
    model_name: str  # Anthropic model
    webhook_bearer_token: str
    webhook_hmac_secret: str
    llm_provider: str = "anthropic"  # used only when mock_mode is False
    gemini_api_key: str | None = None
    gemini_model_name: str = DEFAULT_GEMINI_MODEL
    demo_ui_enabled: bool = True
    max_signature_age_seconds: int = 300  # 5 minutes

    @property
    def mode(self) -> str:
        """"mock" or "real"."""
        return "mock" if self.mock_mode else "real"

    @property
    def provider(self) -> str:
        """Who answers: "mock", "anthropic" or "gemini"."""
        return "mock" if self.mock_mode else self.llm_provider

    def describe_mode(self) -> str:
        """Human-readable line for logs and the CLI banner."""
        if self.provider == "mock":
            return "MOCK MODE (saved sample responses, no API calls, no key needed)"
        if self.provider == "gemini":
            return f"REAL MODE (Gemini API, model={self.gemini_model_name})"
        return f"REAL MODE (Anthropic API, model={self.model_name})"

    def has_key_for(self, provider: str) -> bool:
        return provider == "mock" or bool(
            self.anthropic_api_key if provider == "anthropic" else self.gemini_api_key
        )

    def with_provider(self, provider: str) -> "Settings":
        """A copy of these settings that uses another provider (the browser page's dropdown)."""
        if provider == "mock":
            return replace(self, mock_mode=True)
        return validate(replace(self, mock_mode=False, llm_provider=provider))


def _is_true(value: str) -> bool:
    return value.strip().lower() in ("1", "true", "yes", "on")


def validate(settings: Settings) -> Settings:
    if settings.llm_provider not in ("anthropic", "gemini"):
        raise ConfigError(f"LLM_PROVIDER must be 'anthropic' or 'gemini', not '{settings.llm_provider}'.")
    if not settings.has_key_for(settings.provider):
        key_name = "ANTHROPIC_API_KEY" if settings.provider == "anthropic" else "GEMINI_API_KEY"
        raise ConfigError(
            f"Real mode with provider '{settings.provider}' needs {key_name}. "
            "Set it in .env, or set MOCK_MODE=true to use saved responses."
        )
    return settings


@lru_cache
def get_settings() -> Settings:
    """Settings loaded once per process. FastAPI routes use this; tests override it."""
    return load_settings()


def load_settings(env_file: Path | None = PROJECT_ROOT / ".env") -> Settings:
    """Build Settings from the environment. Values already in the environment win over .env."""
    if env_file is not None and Path(env_file).exists():
        load_dotenv(env_file, override=False)

    return validate(
        Settings(
            mock_mode=_is_true(os.getenv("MOCK_MODE", "true")),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or None,
            model_name=os.getenv("MODEL_NAME") or DEFAULT_ANTHROPIC_MODEL,
            webhook_bearer_token=os.getenv("WEBHOOK_BEARER_TOKEN", ""),
            webhook_hmac_secret=os.getenv("WEBHOOK_HMAC_SECRET", ""),
            llm_provider=(os.getenv("LLM_PROVIDER") or "anthropic").strip().lower(),
            gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
            gemini_model_name=os.getenv("GEMINI_MODEL_NAME") or DEFAULT_GEMINI_MODEL,
            demo_ui_enabled=_is_true(os.getenv("DEMO_UI_ENABLED", "true")),
        )
    )
