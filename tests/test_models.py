import pytest
from pydantic import ValidationError

from app.models import BookingRecord


def valid_record() -> dict:
    return {
        "travellers": {"adults": 2},
        "route": [{"city": "Paris", "iata_code": "CDG"}, {"city": "Rome", "iata_code": "FCO"}],
        "dates": {"departure_date": "2027-06-05", "return_date": "2027-06-09"},
        "cabin_class": "economy",
        "budget": {"amount": 600, "currency": "EUR"},
    }


def test_valid_record():
    record = BookingRecord.model_validate(valid_record())
    assert record.route[1].iata_code == "FCO"
    assert record.missing_info == []


@pytest.mark.parametrize(
    "change",
    [
        {"dates": {"departure_date": "2027-06-09", "return_date": "2027-06-05"}},  # return before departure
        {"route": [{"city": "Paris", "iata_code": "cdg1"}]},  # bad IATA code
        {"budget": {"amount": -5, "currency": "EUR"}},  # negative budget
        {"budget": {"amount": 100, "currency": "euros"}},  # not an ISO currency code
        {"cabin_class": "luxury"},  # not a cabin class
        {"missing_info": [{"field": "hotel", "question": "?"}]},  # unknown field
    ],
)
def test_invalid_records_are_rejected(change):
    with pytest.raises(ValidationError):
        BookingRecord.model_validate({**valid_record(), **change})
