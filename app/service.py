"""The one core function. The CLI, the webhook and the MCP server all call parse_enquiry()."""

import logging

from app.agent import run_agent
from app.config import Settings, load_settings
from app.llm_client import build_client
from app.models import EnquiryResult
from app.reply import draft_reply
from app.tools import ToolBox

logger = logging.getLogger(__name__)


def parse_enquiry(email_text: str, settings: Settings | None = None) -> EnquiryResult:
    settings = settings or load_settings()
    logger.info("Parsing enquiry in %s", settings.describe_mode())

    client = build_client(settings)
    toolbox = ToolBox()
    record = run_agent(email_text, client, toolbox)
    return EnquiryResult(
        mode=settings.mode,
        provider=settings.provider,
        record=record,
        reply_draft=draft_reply(record),
        tool_calls=toolbox.calls,
    )
