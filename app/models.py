"""Pydantic models: the shape of the booking record the agent must return.

If the model's JSON does not match these classes, validation fails and the
agent retries once (see agent.py).
"""

from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, model_validator

# The only field names that can be flagged as missing.
MissingField = Literal["travellers", "route", "dates", "cabin_class", "budget", "special_requests"]


class CabinClass(str, Enum):
    ECONOMY = "economy"
    PREMIUM_ECONOMY = "premium_economy"
    BUSINESS = "business"
    FIRST = "first"


class Travellers(BaseModel):
    adults: int = Field(ge=1)
    children: int = Field(default=0, ge=0)
    infants: int = Field(default=0, ge=0)


class RouteStop(BaseModel):
    """One stop on the trip, in travel order. iata_code is None if the airport is unknown."""

    city: str
    iata_code: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")


class TravelDates(BaseModel):
    departure_date: date | None = None
    return_date: date | None = None
    flexibility: str | None = Field(default=None, description='e.g. "exact" or "+/- 3 days"')

    @model_validator(mode="after")
    def return_after_departure(self) -> "TravelDates":
        if self.departure_date and self.return_date and self.return_date < self.departure_date:
            raise ValueError("return_date cannot be before departure_date")
        return self


class Budget(BaseModel):
    amount: float = Field(gt=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$", description="ISO 4217 code, e.g. GBP")


class MissingInfo(BaseModel):
    field: MissingField
    question: str = Field(description="A polite question to ask the customer")


class BookingRecord(BaseModel):
    travellers: Travellers | None = None
    route: list[RouteStop] = Field(default_factory=list, description="Ordered: origin first")
    dates: TravelDates = Field(default_factory=TravelDates)
    cabin_class: CabinClass | None = None
    budget: Budget | None = None
    special_requests: list[str] = Field(default_factory=list)
    missing_info: list[MissingInfo] = Field(default_factory=list)


class ToolCall(BaseModel):
    name: str
    input: dict
    result: dict


class EnquiryResult(BaseModel):
    """What every entry point (CLI, webhook, MCP, browser page) returns."""

    mode: Literal["mock", "real"]
    provider: Literal["mock", "anthropic", "gemini"]
    record: BookingRecord
    reply_draft: str
    tool_calls: list[ToolCall] = Field(default_factory=list)
