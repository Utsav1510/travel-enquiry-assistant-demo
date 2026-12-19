"""Interchangeable clients with the same create_message() method.

- RealClient calls the Anthropic Messages API.
- GeminiClient calls the Gemini API (see gemini_client.py).
- MockClient replays saved responses from mock_responses/*.json.

All of them return anthropic.types.Message objects, so agent.py runs exactly the
same code (tool calls, retry) whichever is used. Only the client is swapped.
"""

import hashlib
import json
import logging
from pathlib import Path

import anthropic
from anthropic.types import Message

from app.config import PROJECT_ROOT, Settings
from app.prompts import build_user_prompt

MOCK_DIR = PROJECT_ROOT / "mock_responses"
MAX_TOKENS = 2048

logger = logging.getLogger(__name__)


class LLMClientError(Exception):
    """A client could not get a usable answer (no saved mock reply, empty API reply...)."""


class MockResponseNotFound(LLMClientError):
    """Mock mode was asked about an email it has no saved responses for."""


class RealClient:
    def __init__(self, api_key: str, model: str) -> None:
        self._client = anthropic.Anthropic(api_key=api_key, timeout=60.0, max_retries=2)
        self.model = model

    def create_message(self, *, system: str, messages: list, tools: list) -> Message:
        try:
            return self._client.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=messages,
                tools=tools,
            )
        except anthropic.APIError as err:
            raise LLMClientError(f"Anthropic API error for model '{self.model}': {err}") from err


def _fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class MockClient:
    """Finds the saved conversation for an email, then returns its turns in order.

    Each mock file has either "sample_file" (path to a sample email) or "email_text",
    and a list of "turns". Which turn to return = how many assistant messages are
    already in the conversation, so the client itself needs no state.
    """

    def __init__(self, mock_dir: Path = MOCK_DIR) -> None:
        self.calls = 0
        self._scripts: dict[str, list[dict]] = {}
        for path in sorted(mock_dir.glob("*.json")):
            data = json.loads(path.read_text())
            if "sample_file" in data:
                email = (PROJECT_ROOT / data["sample_file"]).read_text()
            else:
                email = data["email_text"]
            self._scripts[_fingerprint(build_user_prompt(email))] = data["turns"]

    def create_message(self, *, system: str, messages: list, tools: list) -> Message:
        self.calls += 1
        turns = self._scripts.get(_fingerprint(messages[0]["content"]))
        if turns is None:
            raise MockResponseNotFound(
                "Mock mode has no saved response for this email. Use one of the files in "
                "samples/, or set MOCK_MODE=false with an ANTHROPIC_API_KEY to call the real API."
            )
        turn_index = sum(1 for m in messages if m["role"] == "assistant")
        if turn_index >= len(turns):
            raise MockResponseNotFound(f"Saved conversation has only {len(turns)} turns.")
        return _to_message(turns[turn_index])


def _to_message(turn: dict) -> Message:
    """Turn a readable saved turn into a real SDK Message object.

    For readability, a saved text block may hold "json" (an object) instead of
    "text"; it is converted to the JSON string the real model would send.
    """
    content = []
    for block in turn["content"]:
        if block["type"] == "text" and "json" in block:
            block = {"type": "text", "text": json.dumps(block["json"], indent=2)}
        content.append(block)
    return Message.model_validate(
        {
            "id": "msg_mock",
            "type": "message",
            "role": "assistant",
            "model": "mock",
            "content": content,
            "stop_reason": turn["stop_reason"],
            "stop_sequence": None,
            "usage": {"input_tokens": 0, "output_tokens": 0},
        }
    )


def build_client(settings: Settings):
    if settings.provider == "mock":
        return MockClient()
    if settings.provider == "gemini":
        from app.gemini_client import GeminiClient  # imported here so mock mode never needs it

        return GeminiClient(api_key=settings.gemini_api_key, model=settings.gemini_model_name)
    return RealClient(api_key=settings.anthropic_api_key, model=settings.model_name)
