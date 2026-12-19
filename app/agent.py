"""The agent loop.

1. Send the email and the two tool definitions to the model.
2. While the model asks for tools (stop_reason == "tool_use"), run them and send back the results.
3. When it stops asking, its text should be the final JSON. Validate it with Pydantic.
4. If validation fails, send the error back once and ask for a fix.
   If it fails again, raise EnquiryParseError with a clear message.
"""

import json
import logging

from pydantic import ValidationError

from app.models import BookingRecord
from app.prompts import SYSTEM_PROMPT, build_retry_prompt, build_user_prompt
from app.tools import TOOL_SCHEMAS, ToolBox

MAX_TURNS = 8  # safety limit on model calls per attempt

logger = logging.getLogger(__name__)


class EnquiryParseError(Exception):
    """The model could not produce a valid booking record."""


def run_agent(email_text: str, client, toolbox: ToolBox | None = None) -> BookingRecord:
    """client is any object with create_message(): MockClient, RealClient or GeminiClient."""
    toolbox = toolbox or ToolBox()
    messages: list[dict] = [{"role": "user", "content": build_user_prompt(email_text)}]

    final_text = _run_until_final_answer(client, messages, toolbox)
    try:
        record = parse_record(final_text)
    except (ValidationError, ValueError) as first_error:
        logger.warning("Final JSON failed validation, retrying once: %s", first_error)
        messages.append({"role": "user", "content": build_retry_prompt(first_error)})
        final_text = _run_until_final_answer(client, messages, toolbox)
        try:
            record = parse_record(final_text)
        except (ValidationError, ValueError) as second_error:
            raise EnquiryParseError(
                f"The model's booking record failed validation twice. Last error: {second_error}"
            ) from second_error

    return _merge_flags(record, toolbox)


def _run_until_final_answer(client, messages: list[dict], toolbox: ToolBox) -> str:
    for turn in range(1, MAX_TURNS + 1):
        logger.info("Model call %d (waiting for the model...)", turn)
        response = client.create_message(system=SYSTEM_PROMPT, messages=messages, tools=TOOL_SCHEMAS)
        messages.append(
            {"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in response.content]}
        )

        if response.stop_reason != "tool_use":
            return "".join(block.text for block in response.content if block.type == "text")

        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                result = toolbox.run(block.name, block.input)
                tool_results.append(
                    {"type": "tool_result", "tool_use_id": block.id, "content": json.dumps(result)}
                )
        messages.append({"role": "user", "content": tool_results})

    raise EnquiryParseError(f"The agent did not finish within {MAX_TURNS} turns.")


def parse_record(text: str) -> BookingRecord:
    """Pull the JSON object out of the model's text (ignoring any stray fences) and validate it."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("The reply did not contain a JSON object.")
    return BookingRecord.model_validate_json(text[start : end + 1])


def _merge_flags(record: BookingRecord, toolbox: ToolBox) -> BookingRecord:
    """Make sure everything flagged with the tool ends up in missing_info, once per field."""
    merged = {item.field: item for item in toolbox.flags}
    for item in record.missing_info:
        merged.setdefault(item.field, item)
    return record.model_copy(update={"missing_info": list(merged.values())})
