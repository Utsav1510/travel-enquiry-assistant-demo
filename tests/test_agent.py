"""The agent loop in mock mode: the 5 samples, the validation retry, and unknown emails."""

import pytest

from app.agent import EnquiryParseError, run_agent
from app.llm_client import MockClient, MockResponseNotFound
from app.service import parse_enquiry
from tests.conftest import fixture_email, read_sample

# sample file -> (expected IATA codes in order, expected missing fields)
EXPECTED = {
    "01_family_tokyo.txt": (["LHR", "HND", "LHR"], []),
    "02_business_multicity.txt": (["FRA", "SIN", "SYD", "FRA"], ["dates", "budget"]),
    "03_honeymoon_bali.txt": (["DUB", "DPS", "DUB"], ["dates", "cabin_class"]),
    "04_group_ski.txt": (["MAN", "GVA", "MAN"], ["travellers", "budget"]),
    "05_nepal_trek.txt": (["YYZ", "KTM", None, "KTM", "YYZ"], ["route"]),
}


@pytest.mark.parametrize("sample", EXPECTED)
def test_samples_parse_in_mock_mode(sample, settings):
    codes, missing = EXPECTED[sample]
    result = parse_enquiry(read_sample(sample), settings)

    assert result.mode == "mock"
    assert [stop.iata_code for stop in result.record.route] == codes
    assert [item.field for item in result.record.missing_info] == missing


def test_reply_asks_only_for_missing_info(settings):
    result = parse_enquiry(read_sample("04_group_ski.txt"), settings)
    assert "6 or 7 travellers" in result.reply_draft
    assert "budget" in result.reply_draft
    assert "cabin" not in result.reply_draft.lower()  # cabin class was given, so not asked


def test_complete_enquiry_reply_asks_nothing(settings):
    result = parse_enquiry(read_sample("01_family_tokyo.txt"), settings)
    assert "everything we need" in result.reply_draft


def test_retry_once_then_succeeds():
    client = MockClient()
    record = run_agent(fixture_email("test_retry_succeeds"), client)
    assert record.cabin_class.value == "economy"
    assert client.calls == 3  # tool call turn, bad JSON, corrected JSON


def test_retry_fails_twice_gives_clear_error():
    client = MockClient()
    with pytest.raises(EnquiryParseError, match="failed validation twice"):
        run_agent(fixture_email("test_retry_fails"), client)
    assert client.calls == 2  # first answer + exactly one retry


def test_unknown_email_in_mock_mode():
    with pytest.raises(MockResponseNotFound, match="MOCK_MODE=false"):
        run_agent("A brand new enquiry nobody saved a response for.", MockClient())
