"""Print the Gemini models your GEMINI_API_KEY can use for generateContent.

    python scripts/list_gemini_models.py
"""

import sys
from pathlib import Path

from google import genai

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so "app" imports work

from app.config import load_settings  # noqa: E402


def main() -> None:
    settings = load_settings()
    if not settings.gemini_api_key:
        sys.exit("GEMINI_API_KEY is not set in .env")
    client = genai.Client(api_key=settings.gemini_api_key)
    for model in client.models.list():
        if "generateContent" in (model.supported_actions or []):
            print(model.name.removeprefix("models/"))


if __name__ == "__main__":
    main()
