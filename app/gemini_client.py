"""GeminiClient: lets the same agent loop run on Google's Gemini API.

It is an adapter. agent.py speaks the Anthropic message format, so this class:
  1. converts our tools and messages into Gemini's format,
  2. calls Gemini with automatic function calling turned OFF (our agent loop runs the tools),
  3. converts Gemini's reply back into an anthropic.types.Message.

Gemini attaches "thought signatures" to its replies and expects them back unchanged
on the next call, so we keep each raw Gemini reply and resend it as-is instead of
rebuilding it. That is why one GeminiClient is used for one enquiry only.
"""

import json

from anthropic.types import Message
from google import genai
from google.genai import errors, types

from app.llm_client import LLMClientError

TIMEOUT_MS = 60_000  # give up on a single Gemini call after 60 seconds
RETRY_ATTEMPTS = 3  # retry busy (429/5xx) errors a few times, then report them


class GeminiClient:
    def __init__(self, api_key: str, model: str) -> None:
        http_options = types.HttpOptions(
            timeout=TIMEOUT_MS, retry_options=types.HttpRetryOptions(attempts=RETRY_ATTEMPTS)
        )
        self._client = genai.Client(api_key=api_key, http_options=http_options)
        self.model = model
        self._raw_replies: list[types.Content] = []  # Gemini's own replies, in order

    def create_message(self, *, system: str, messages: list, tools: list) -> Message:
        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=[_to_function_declaration(t) for t in tools])],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        try:
            response = self._client.models.generate_content(
                model=self.model, contents=self._to_gemini_contents(messages), config=config
            )
        except errors.APIError as err:
            raise LLMClientError(_explain(err, self.model)) from err
        if not response.candidates or not response.candidates[0].content or not response.candidates[0].content.parts:
            raise LLMClientError("Gemini returned an empty reply (it may have been blocked).")

        reply = response.candidates[0].content
        self._raw_replies.append(reply)
        return _to_anthropic_message(reply, self.model)

    def _to_gemini_contents(self, messages: list) -> list[types.Content]:
        contents: list[types.Content] = []
        tool_names: dict[str, str] = {}  # tool_use id -> tool name (Gemini wants the name back)
        assistant_turn = 0

        for message in messages:
            if message["role"] == "assistant":
                for block in message["content"]:
                    if block["type"] == "tool_use":
                        tool_names[block["id"]] = block["name"]
                contents.append(self._raw_replies[assistant_turn])  # resend Gemini's reply unchanged
                assistant_turn += 1
            elif isinstance(message["content"], str):
                contents.append(types.Content(role="user", parts=[types.Part(text=message["content"])]))
            else:  # a list of tool results
                parts = [
                    types.Part(
                        function_response=types.FunctionResponse(
                            id=_gemini_id(block["tool_use_id"]),
                            name=tool_names[block["tool_use_id"]],
                            response=json.loads(block["content"]),
                        )
                    )
                    for block in message["content"]
                ]
                contents.append(types.Content(role="user", parts=parts))
        return contents


def _explain(err: errors.APIError, model: str) -> str:
    """Turn a Gemini API error into a message that says what to do."""
    if err.code == 404:
        hint = "Run python scripts/list_gemini_models.py and set GEMINI_MODEL_NAME in .env."
    elif err.code in (429, 503, 504):
        hint = "Gemini is busy or rate-limited. Try again in a minute, or set another GEMINI_MODEL_NAME."
    elif err.code in (400, 401, 403):
        hint = "Check GEMINI_API_KEY in .env."
    else:
        hint = "See the message above."
    return f"Gemini API error {err.code} for model '{model}': {err.message}. {hint}"


def _to_function_declaration(tool: dict) -> types.FunctionDeclaration:
    return types.FunctionDeclaration(
        name=tool["name"],
        description=tool["description"],
        parameters_json_schema=tool["input_schema"],
    )


GENERATED_ID_PREFIX = "gemini_call_"


def _gemini_id(tool_use_id: str) -> str | None:
    """Ids we made up ourselves (Gemini sent none) are not sent back."""
    return None if tool_use_id.startswith(GENERATED_ID_PREFIX) else tool_use_id


def _to_anthropic_message(reply: types.Content, model: str) -> Message:
    content = []
    for n, part in enumerate(reply.parts):
        if part.function_call:
            call = part.function_call
            content.append(
                {
                    "type": "tool_use",
                    "id": call.id or f"{GENERATED_ID_PREFIX}{n}",
                    "name": call.name,
                    "input": dict(call.args or {}),
                }
            )
        elif part.text and not part.thought:  # skip the model's internal "thinking" text
            content.append({"type": "text", "text": part.text})

    has_tool_calls = any(block["type"] == "tool_use" for block in content)
    return Message.model_validate(
        {
            "id": "msg_gemini",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": content,
            "stop_reason": "tool_use" if has_tool_calls else "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 0, "output_tokens": 0},
        }
    )
