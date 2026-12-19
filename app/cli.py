"""Command line entry point.

    python -m app.cli samples/01_family_tokyo.txt
    python -m app.cli --all
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from app.agent import EnquiryParseError
from app.config import PROJECT_ROOT, ConfigError, load_settings
from app.llm_client import LLMClientError
from app.service import parse_enquiry


def main() -> int:
    parser = argparse.ArgumentParser(description="Parse a travel enquiry email.")
    parser.add_argument("files", nargs="*", help="Enquiry email .txt files")
    parser.add_argument("--all", action="store_true", help="Run every file in samples/")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        settings = load_settings()
    except ConfigError as err:
        print(f"Config error: {err}", file=sys.stderr)
        return 2

    files = sorted((PROJECT_ROOT / "samples").glob("*.txt")) if args.all else [Path(f) for f in args.files]
    if not files:
        parser.error("give at least one file, or --all")

    print(f"=== Running in {settings.describe_mode()} ===")
    exit_code = 0
    for path in files:
        print(f"\n--- {path.name} ---")
        try:
            result = parse_enquiry(path.read_text(), settings)
        except (EnquiryParseError, LLMClientError) as err:
            print(f"ERROR: {err}")
            exit_code = 1
            continue
        print(json.dumps(result.model_dump(mode="json")["record"], indent=2))
        print(f"\nMode: {result.mode} (provider: {result.provider})\n\nDraft reply:\n{result.reply_draft}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
