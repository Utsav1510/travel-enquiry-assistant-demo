"""The Gemini adapter, tested with a fake Gemini client (no network, no key)."""

import json
from types import SimpleNamespace

import pytest
from google.genai import types

from app.agent import run_agent
from app.gemini_client import GeminiClient
from app.llm_client import LLMClientError

FINAL_JSON = {
    "travellers": {"adults": 2},
    "route": [{"city": "Paris", "iata_code": "CDG"}, {"city": "Rome", "iata_code": "FCO"}],
    "dates": {"departure_date": "2027-06-05", "return_date": "2027-06-09"},
    "cabin_class": "economy",
    "budget": {"amount": 600, "currency": "EUR"},
}


class FakeModels:
    """Stands in for genai.Client().models and returns scripted replies."""

    def __init__(self, replies: list[types.Content]) -> None:
        self.replies = replies
        self.requests: list[dict] = []

    def generate_content(self, *, model, contents, config):
        self.requests.append({"model": model, "contents": list(contents), "config": config})
        reply = self.replies[len(self.requests) - 1]
        return SimpleNamespace(candidates=[SimpleNamespace(content=reply)] if reply else [])


def gemini_client_with(replies) -> tuple[GeminiClient, FakeModels]:
    client = GeminiClient(api_key="fake-key", model="gemini-test")
    fake = FakeModels(replies)
    client._client = SimpleNamespace(models=fake)
    return client, fake


def tool_call_reply() -> types.Content:
    return types.Content(
        role="model",
        parts=[
            types.Part(function_call=types.FunctionCall(id="call_1", name="lookup_airport", args={"city": "Paris"})),
            types.Part(function_call=types.FunctionCall(name="lookup_airport", args={"city": "Rome"})),  # no id
        ],
    )


def text_reply(text: str) -> types.Content:
    return types.Content(role="model", parts=[types.Part(text=text)])


def test_agent_loop_runs_on_gemini():
    first = tool_call_reply()
    client, fake = gemini_client_with([first, text_reply(json.dumps(FINAL_JSON))])

    record = run_agent("Two adults, Paris to Rome.", client)

    assert [stop.iata_code for stop in record.route] == ["CDG", "FCO"]
    assert len(fake.requests) == 2

    # Our tools were declared, and Gemini's own automatic tool calling was switched off.
    config = fake.requests[0]["config"]
    names = [f.name for f in config.tools[0].function_declarations]
    assert names == ["lookup_airport", "flag_missing_info"]
    assert config.automatic_function_calling.disable is True

    # Second call: user prompt, Gemini's first reply resent unchanged, then our tool results.
    user, model_turn, results = fake.requests[1]["contents"]
    assert user.role == "user"
    assert model_turn is first
    responses = [part.function_response for part in results.parts]
    assert [r.name for r in responses] == ["lookup_airport", "lookup_airport"]
    assert [r.id for r in responses] == ["call_1", None]  # ids we invented are not sent back
    assert responses[0].response["iata_code"] == "CDG"


def test_thinking_text_is_ignored():
    reply = types.Content(
        role="model",
        parts=[types.Part(text="secret reasoning", thought=True), types.Part(text=json.dumps(FINAL_JSON))],
    )
    client, _ = gemini_client_with([reply])
    record = run_agent("Two adults, Paris to Rome.", client)
    assert record.budget.currency == "EUR"


def test_empty_gemini_reply_gives_clear_error():
    client, _ = gemini_client_with([None])
    with pytest.raises(LLMClientError, match="empty reply"):
        run_agent("anything", client)


def test_gemini_api_error_becomes_clear_message():
    from google.genai import errors

    client, fake = gemini_client_with([])

    def busy(**kwargs):
        raise errors.ServerError(503, {"error": {"code": 503, "message": "high demand", "status": "UNAVAILABLE"}})

    fake.generate_content = busy
    with pytest.raises(LLMClientError, match="Gemini is busy"):
        run_agent("anything", client)
