"""Demo client: signs a sample email and POSTs it to the running webhook.

    uvicorn app.webhook:app          # in one terminal
    python scripts/send_signed_request.py samples/01_family_tokyo.txt   # in another
"""

import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so "app" imports work

from app.config import load_settings  # noqa: E402
from app.security import compute_signature  # noqa: E402

URL = "http://127.0.0.1:8000/webhook/enquiry"


def main() -> None:
    sample = Path(sys.argv[1] if len(sys.argv) > 1 else "samples/01_family_tokyo.txt")
    settings = load_settings()

    body = json.dumps({"email_text": sample.read_text()}).encode()
    timestamp = str(int(time.time()))
    headers = {
        "Authorization": f"Bearer {settings.webhook_bearer_token}",
        "X-Timestamp": timestamp,
        "X-Signature": compute_signature(settings.webhook_hmac_secret, timestamp, body),
        "Content-Type": "application/json",
    }
    response = httpx.post(URL, content=body, headers=headers, timeout=120)
    print(response.status_code)
    print(json.dumps(response.json(), indent=2))


if __name__ == "__main__":
    main()
