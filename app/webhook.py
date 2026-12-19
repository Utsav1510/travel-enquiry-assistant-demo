"""FastAPI app with POST /webhook/enquiry.

Order of checks: bearer token -> timestamp + HMAC signature of the RAW body -> JSON body -> agent.
We read the raw bytes ourselves because the signature is over the exact bytes sent;
re-serialising parsed JSON could change spacing and break the check.

Run it with:  uvicorn app.webhook:app --reload
Then open http://127.0.0.1:8000 for the browser page.
"""

import logging
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from app.agent import EnquiryParseError
from app.config import Settings, get_settings
from app.llm_client import LLMClientError
from app.security import AuthError, check_bearer_token, check_signature
from app.service import parse_enquiry
from app.ui import router as ui_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Webhook starting in %s", get_settings().describe_mode())
    yield


app = FastAPI(title="travel-enquiry-assistant", lifespan=lifespan)
app.include_router(ui_router)  # the browser page for trying enquiries (see ui.py)


class EnquiryIn(BaseModel):
    email_text: str = Field(min_length=1)


@app.get("/health")
def health(settings: Settings = Depends(get_settings)) -> dict:
    return {"status": "ok", "mode": settings.mode}


@app.post("/webhook/enquiry")
async def receive_enquiry(request: Request, settings: Settings = Depends(get_settings)) -> dict:
    raw_body = await request.body()

    try:
        check_bearer_token(request.headers.get("Authorization"), settings.webhook_bearer_token)
        check_signature(
            raw_body,
            request.headers.get("X-Timestamp"),
            request.headers.get("X-Signature"),
            settings.webhook_hmac_secret,
            settings.max_signature_age_seconds,
        )
    except AuthError as err:
        logger.warning("Rejected webhook call: %s", err)
        raise HTTPException(status_code=401, detail=str(err), headers={"WWW-Authenticate": "Bearer"})

    try:
        payload = EnquiryIn.model_validate_json(raw_body)
    except ValidationError:
        raise HTTPException(status_code=422, detail='Body must be JSON: {"email_text": "..."}')

    try:
        # The agent is ordinary blocking code, so run it in a worker thread.
        result = await run_in_threadpool(parse_enquiry, payload.email_text, settings)
    except (EnquiryParseError, LLMClientError) as err:
        raise HTTPException(status_code=422, detail=str(err))

    return result.model_dump(mode="json")
