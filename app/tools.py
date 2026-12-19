"""The two tools the agent can call, plus their JSON schemas for the API.

- lookup_airport: finds a city's IATA code in data/airports.json (no guessing codes).
- flag_missing_info: records something the customer still needs to tell us.

ToolBox holds the flags (and a log of every call) for one enquiry, so a fresh one is made per run.
"""

import json
import logging
from functools import lru_cache
from typing import get_args

from app.config import PROJECT_ROOT
from app.models import MissingField, MissingInfo

AIRPORTS_FILE = PROJECT_ROOT / "data" / "airports.json"

logger = logging.getLogger(__name__)

TOOL_SCHEMAS = [
    {
        "name": "lookup_airport",
        "description": (
            "Look up the main airport and IATA code for a city. "
            "Call it for every city in the route instead of guessing codes."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"city": {"type": "string", "description": "City name, e.g. London"}},
            "required": ["city"],
        },
    },
    {
        "name": "flag_missing_info",
        "description": (
            "Flag information the customer did not give (or gave too vaguely) "
            "and that we need before we can quote. Call once per missing item."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "field": {"type": "string", "enum": list(get_args(MissingField))},
                "question": {"type": "string", "description": "Polite question to ask the customer"},
            },
            "required": ["field", "question"],
        },
    },
]


@lru_cache
def load_airports() -> list[dict]:
    return json.loads(AIRPORTS_FILE.read_text())


def lookup_airport(city: str) -> dict:
    """Match on city name, an alias (e.g. "Bali") or the IATA code itself, ignoring case."""
    wanted = city.strip().lower()
    for airport in load_airports():
        names = [airport["city"], airport["iata_code"], *airport.get("aliases", [])]
        if wanted in (name.lower() for name in names):
            return {"found": True, **airport}
    return {"found": False, "city": city, "message": f"No airport found for '{city}' in our list."}


class ToolBox:
    """Runs tool calls for one enquiry and remembers the missing-info flags."""

    def __init__(self) -> None:
        self.flags: list[MissingInfo] = []
        self.calls: list[dict] = []  # shown on the browser page so you can watch the agent work

    def run(self, name: str, tool_input: dict) -> dict:
        if name == "lookup_airport":
            result = lookup_airport(tool_input["city"])
        elif name == "flag_missing_info":
            result = self.flag_missing_info(tool_input["field"], tool_input["question"])
        else:
            result = {"error": f"Unknown tool: {name}"}
        logger.info("Tool call: %s(%s) -> %s", name, tool_input, result)
        self.calls.append({"name": name, "input": tool_input, "result": result})
        return result

    def flag_missing_info(self, field: str, question: str) -> dict:
        try:
            self.flags.append(MissingInfo(field=field, question=question))
        except ValueError as err:  # pydantic's ValidationError is a ValueError
            return {"recorded": False, "error": str(err)}
        return {"recorded": True, "field": field}
