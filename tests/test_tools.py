from app.tools import ToolBox, lookup_airport


def test_lookup_by_city_ignores_case():
    result = lookup_airport("london")
    assert result["found"] is True
    assert result["iata_code"] == "LHR"


def test_lookup_by_alias():
    assert lookup_airport("Bali")["iata_code"] == "DPS"


def test_lookup_unknown_city():
    result = lookup_airport("Atlantis")
    assert result["found"] is False
    assert "Atlantis" in result["message"]


def test_flag_missing_info_is_recorded():
    toolbox = ToolBox()
    result = toolbox.run("flag_missing_info", {"field": "budget", "question": "What is your budget?"})
    assert result == {"recorded": True, "field": "budget"}
    assert toolbox.flags[0].field == "budget"


def test_flag_with_unknown_field_is_refused():
    toolbox = ToolBox()
    result = toolbox.run("flag_missing_info", {"field": "hotel", "question": "Which hotel?"})
    assert result["recorded"] is False
    assert toolbox.flags == []


def test_unknown_tool_returns_error():
    assert "error" in ToolBox().run("book_flight", {})
