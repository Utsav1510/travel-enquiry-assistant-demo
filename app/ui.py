"""Routes for the browser page you use to try enquiries by hand.

    GET  /              the page (app/static/index.html)
    GET  /api/options   which providers have keys, plus the sample emails
    POST /api/parse     {"email_text": "...", "provider": "mock" | "anthropic" | "gemini"}

These routes have no bearer/HMAC check, because a browser cannot keep the HMAC secret.
They are meant for local testing only: uvicorn listens on 127.0.0.1 by default.
Set DEMO_UI_ENABLED=false in .env to switch them off (they then return 404).
The webhook (/webhook/enquiry) keeps its full auth either way.
"""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.agent import EnquiryParseError
from app.config import PROJECT_ROOT, PROVIDERS, ConfigError, Settings, get_settings
from app.llm_client import LLMClientError
from app.service import parse_enquiry

STATIC_DIR = PROJECT_ROOT / "app" / "static"

router = APIRouter()


def require_demo_ui(settings: Settings = Depends(get_settings)) -> Settings:
    if not settings.demo_ui_enabled:
        raise HTTPException(status_code=404, detail="Demo UI is disabled (DEMO_UI_ENABLED=false).")
    return settings


class ParseRequest(BaseModel):
    email_text: str = Field(min_length=1)
    provider: Literal["mock", "anthropic", "gemini"] = "mock"


@router.get("/", include_in_schema=False)
def index(settings: Settings = Depends(require_demo_ui)) -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@router.get("/api/options")
def options(settings: Settings = Depends(require_demo_ui)) -> dict:
    samples = [
        {"name": path.stem, "text": path.read_text()}
        for path in sorted((PROJECT_ROOT / "samples").glob("*.txt"))
    ]
    return {
        "default_provider": settings.provider,
        "providers": [{"name": p, "available": settings.has_key_for(p)} for p in PROVIDERS],
        "samples": samples,
    }


@router.post("/api/parse")
async def parse(body: ParseRequest, settings: Settings = Depends(require_demo_ui)) -> dict:
    try:
        chosen = settings.with_provider(body.provider)
    except ConfigError as err:
        raise HTTPException(status_code=400, detail=str(err))

    try:
        result = await run_in_threadpool(parse_enquiry, body.email_text, chosen)
    except (EnquiryParseError, LLMClientError) as err:
        raise HTTPException(status_code=422, detail=str(err))
    except Exception as err:  # e.g. a wrong API key or a network error from the real API
        raise HTTPException(status_code=502, detail=f"{type(err).__name__}: {err}")

    return result.model_dump(mode="json")
