"""The MCP tool must give the same answer as the core service."""

import asyncio

from app.mcp_server import mcp
from app.service import parse_enquiry
from tests.conftest import read_sample


def test_parse_enquiry_tool_is_listed():
    tools = asyncio.run(mcp.list_tools())
    assert "parse_enquiry" in [tool.name for tool in tools]


def test_mcp_tool_matches_service(settings):
    email = read_sample("03_honeymoon_bali.txt")
    result = asyncio.run(mcp.call_tool("parse_enquiry", {"email_text": email}))

    expected = parse_enquiry(email, settings).model_dump(mode="json")
    assert result.structured_content == expected
    assert result.structured_content["mode"] == "mock"
