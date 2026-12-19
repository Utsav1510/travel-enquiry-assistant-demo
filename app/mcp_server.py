"""MCP server exposing one tool, parse_enquiry, that reuses service.parse_enquiry().

Run it with:  python -m app.mcp_server   (talks MCP over stdin/stdout)
Logs go to stderr, because stdout is reserved for MCP messages.
"""

import logging

from mcp.server.mcpserver import MCPServer

from app.config import load_settings
from app.models import EnquiryResult
from app.service import parse_enquiry as parse_enquiry_core

logger = logging.getLogger(__name__)

mcp = MCPServer("travel-enquiry-assistant")


@mcp.tool()
def parse_enquiry(email_text: str) -> EnquiryResult:
    """Parse a free-text travel enquiry email into a structured booking record
    and a draft reply that asks only for the missing information."""
    return parse_enquiry_core(email_text)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")  # stderr
    logger.info("MCP server starting in %s", load_settings().describe_mode())
    mcp.run()
