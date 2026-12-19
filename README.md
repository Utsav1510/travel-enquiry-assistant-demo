# travel-enquiry-assistant

A small portfolio demo. It reads a free-text travel enquiry email, uses Claude as a
small **tool-using agent** to turn it into a structured booking record, and drafts a
reply that asks the customer **only for what is missing**.

It can be used four ways, all sharing one core function:

- a **browser page** (`http://127.0.0.1:8000`) to try enquiries by hand
- a **CLI** (`python -m app.cli`)
- a **FastAPI webhook** (`POST /webhook/enquiry`) protected by a bearer token and an HMAC signature
- an **MCP server** with a `parse_enquiry` tool (for Claude Desktop or any MCP client)

**Live demo (mock mode):** https://travel-enquiry-assistant-demo.vercel.app

**MOCK_MODE is on by default**, so everything (browser page, CLI, webhook, MCP tool and
tests) runs for free with no API key. For real answers, pick **Anthropic (Claude)** or
**Google Gemini** as the provider.

## Architecture

```mermaid
flowchart LR
    UI["Browser page<br/>app/ui.py + static/index.html"] --> SVC
    CLI["CLI<br/>app/cli.py"] --> SVC
    WH["Webhook<br/>app/webhook.py<br/>bearer + HMAC checks"] --> SVC
    MCP["MCP server<br/>app/mcp_server.py"] --> SVC
    SVC["parse_enquiry()<br/>app/service.py"] --> AGENT
    AGENT["Agent loop<br/>app/agent.py"] <--> CLIENT{"Provider?"}
    CLIENT -- "mock" --> MOCK["MockClient<br/>mock_responses/*.json"]
    CLIENT -- "anthropic" --> REAL["RealClient<br/>Anthropic API"]
    CLIENT -- "gemini" --> GEM["GeminiClient (adapter)<br/>Gemini API"]
    AGENT --> TOOLS["Tools<br/>lookup_airport → data/airports.json<br/>flag_missing_info"]
    AGENT --> VALID["Pydantic validation<br/>app/models.py<br/>(retry once)"]
    SVC --> REPLY["Draft reply<br/>app/reply.py"]
```

How one enquiry flows:

1. The email and two tool definitions are sent to the model.
2. While the model asks for tools, the agent runs them and sends back the results:
   - `lookup_airport(city)` finds the IATA code in `data/airports.json` (the model never guesses codes)
   - `flag_missing_info(field, question)` records something the customer still needs to tell us
3. The model's final answer is JSON. It is validated against `BookingRecord`.
   If validation fails, the error is sent back **once** for a fix. A second failure
   raises a clear `EnquiryParseError` (the webhook returns it as a 422).
4. `reply.py` turns `missing_info` into a short, polite reply.

Only the client changes between providers. Every client has the same
`create_message()` method and returns the same Anthropic-style `Message` object
(text blocks, tool_use blocks, `stop_reason`), so the agent loop, the tool calls and
the retry run exactly the same code whichever provider answers.

- `MockClient` replays saved conversations.
- `RealClient` calls the Anthropic API directly.
- `GeminiClient` is an **adapter**: it converts our tools and messages to Gemini's
  format, calls Gemini with its automatic function calling turned off (our loop runs
  the tools), and converts the reply back. Gemini expects its own earlier replies back
  unchanged (they carry "thought signatures"), so the adapter keeps and resends them.

## Project layout

| Path | What it does |
| --- | --- |
| `app/config.py` | Reads `.env`, decides mock or real mode, fails fast if real mode has no key |
| `app/models.py` | Pydantic models: travellers, ordered route, dates, cabin, budget, requests, missing_info |
| `app/prompts.py` | System prompt, user prompt and retry prompt |
| `app/tools.py` | The two tools, their JSON schemas, and `ToolBox` which runs them |
| `app/llm_client.py` | `RealClient` (Anthropic API), `MockClient` (saved responses), `build_client()` |
| `app/gemini_client.py` | `GeminiClient`, the adapter that runs the same loop on Gemini |
| `app/agent.py` | The tool-use loop and the single validation retry |
| `app/reply.py` | Template reply asking only for missing info |
| `app/service.py` | `parse_enquiry()`, the one function every entry point calls |
| `app/security.py` | Bearer token check, HMAC-SHA256 signature and timestamp check |
| `app/webhook.py` | FastAPI app: `POST /webhook/enquiry`, `GET /health` |
| `app/ui.py` | Browser page routes: `GET /`, `GET /api/options`, `POST /api/parse` |
| `app/static/index.html` | The browser page (plain HTML, CSS and JavaScript, no build step) |
| `app/mcp_server.py` | MCP server exposing the `parse_enquiry` tool |
| `app/cli.py` | Command line entry point |
| `data/airports.json` | 30 airports (city, IATA code, aliases such as "Bali") |
| `samples/` | 5 fictional enquiry emails |
| `mock_responses/` | Saved agent conversations for each sample, plus 2 test-only retry cases |
| `scripts/send_signed_request.py` | Signs a sample and posts it to the running webhook |
| `scripts/list_gemini_models.py` | Lists the Gemini models your key can use |
| `tests/` | pytest suite, all in mock mode |

## Setup

Needs Python 3.10 or newer (the MCP library requires it).

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Then put your own random values in `.env` for the webhook secrets:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

`.env` is in `.gitignore`. Never commit it.

## Try it in your browser

```bash
uvicorn app.webhook:app --reload
```

Open <http://127.0.0.1:8000>. Load a sample (or paste your own email), pick a
provider and press **Parse enquiry**. The page shows the route with IATA codes, the
details, what is missing, the draft reply, every tool call the agent made, and the raw JSON.

- **Mock** works with no key, but only for the 5 sample emails.
- **Anthropic** and **Gemini** are enabled in the dropdown once their key is in `.env`
  (restart uvicorn after editing `.env`). Use these to test your own text.

The page's `/api/parse` route has **no auth**, because a browser cannot keep the HMAC
secret. It is for local testing only: uvicorn listens on 127.0.0.1 by default. Set
`DEMO_UI_ENABLED=false` to switch the page off. The webhook keeps its full auth either way.

## Mock mode (default, free)

`MOCK_MODE=true` in `.env` (or leave it unset). No API key needed.

```bash
python -m app.cli --all                              # all 5 samples
python -m app.cli samples/02_business_multicity.txt  # one sample
```

Every run says which mode it is in, in the banner, the logs and the `"mode"` field:

```
=== Running in MOCK MODE (saved sample responses, no API calls, no key needed) ===
INFO app.tools: Tool call: lookup_airport({'city': 'Frankfurt'}) -> {'found': True, ... 'iata_code': 'FRA' ...}
```

Mock mode only knows the emails in `samples/`. Any other email gets a clear error
telling you to switch to real mode.

## Real mode: Anthropic or Gemini

In `.env`, for Claude:

```
MOCK_MODE=false
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
MODEL_NAME=claude-sonnet-5-5
```

or for Gemini (free key at <https://aistudio.google.com/apikey>):

```
MOCK_MODE=false
LLM_PROVIDER=gemini
GEMINI_API_KEY=...
GEMINI_MODEL_NAME=gemini-3.8-flash
```

The same commands now call the API and show `REAL MODE (Anthropic API, model=...)` or
`REAL MODE (Gemini API, model=...)`. If the chosen provider's key is missing, the app
stops at startup with a clear message. Gemini model names change often; to see which
ones your key can use, run `python scripts/list_gemini_models.py`.

On the browser page you can switch provider per request without editing `MOCK_MODE`,
as long as that provider's key is in `.env`.

## Webhook

```bash
uvicorn app.webhook:app --reload
python scripts/send_signed_request.py samples/01_family_tokyo.txt   # in a second terminal
```

Every request needs three headers:

| Header | Value |
| --- | --- |
| `Authorization` | `Bearer <WEBHOOK_BEARER_TOKEN>` |
| `X-Timestamp` | Unix time in seconds |
| `X-Signature` | hex HMAC-SHA256 of `"<timestamp>." + raw body`, keyed with `WEBHOOK_HMAC_SECRET` |

The server returns **401** if the token is missing or wrong, the signature is missing
or wrong, the body was changed, or the timestamp is missing, invalid or more than
5 minutes away from now. Because the timestamp is part of what is signed, an old
request cannot be replayed with a fresh timestamp. Comparisons use
`hmac.compare_digest` so they take the same time whatever the input.

Body: `{"email_text": "..."}`. Response: `{"mode": ..., "provider": ..., "record": {...}, "reply_draft": "...", "tool_calls": [...]}`.

## MCP server

```bash
python -m app.mcp_server
```

To use it from Claude Desktop, add this to `claude_desktop_config.json`
(use your own absolute paths):

```json
{
  "mcpServers": {
    "travel-enquiry-assistant": {
      "command": "/ABSOLUTE/PATH/travel/.venv/bin/python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/ABSOLUTE/PATH/travel"
    }
  }
}
```

Then paste one of the sample emails into Claude and ask it to parse the enquiry.

## Hosting (Vercel)

The live demo runs on Vercel from this repo. `pyproject.toml` tells Vercel where the
FastAPI app is (`[tool.vercel] entrypoint = "app.webhook:app"`), and every push to
`main` redeploys. The hosted copy runs with `MOCK_MODE=true` and **no API keys**, so it
costs nothing; only the 5 sample emails work there. Its webhook secrets are set as
Vercel environment variables, separate from your local `.env`.

## Tests

```bash
pytest
```

The tests force mock mode, so they need no key and cost nothing. They cover:

- all 5 samples: route IATA codes in order and the expected missing fields
- the reply asks only for missing info
- validation retry: bad JSON then good JSON succeeds; bad twice gives a clear error
- every webhook auth failure: missing header, wrong scheme, empty or wrong token,
  missing or wrong signature, tampered body, missing, non-numeric, old and future timestamp
- airport lookup, model validation rules, config defaults and provider keys, and the MCP tool matching the service
- the Gemini adapter, with a fake Gemini client: tool declarations, tool results sent back with the right
  names, Gemini's own replies resent unchanged, thinking text ignored, empty replies
- the browser page: page served, provider list, mock parse, missing key, page switched off

## Example output

`python -m app.cli samples/02_business_multicity.txt` (mock mode):

```json
{
  "travellers": { "adults": 1, "children": 0, "infants": 0 },
  "route": [
    { "city": "Frankfurt", "iata_code": "FRA" },
    { "city": "Singapore", "iata_code": "SIN" },
    { "city": "Sydney", "iata_code": "SYD" },
    { "city": "Frankfurt", "iata_code": "FRA" }
  ],
  "dates": {
    "departure_date": "2027-03-03",
    "return_date": null,
    "flexibility": "Singapore to Sydney about 3 days after arrival; return date open"
  },
  "cabin_class": "business",
  "budget": null,
  "special_requests": ["Lounge access", "Aisle seat on every flight"],
  "missing_info": [
    { "field": "dates", "question": "When would you like to fly home from Sydney to Frankfurt? An approximate date is fine for now." },
    { "field": "budget", "question": "Do you have a budget in mind for these flights, and in which currency?" }
  ]
}
```

```
Draft reply:
Hello,

Thank you for your enquiry about travelling from Frankfurt to Singapore to Sydney.

To put together the best options for you, could you please let us know:
1. When would you like to fly home from Sydney to Frankfurt? An approximate date is fine for now.
2. Do you have a budget in mind for these flights, and in which currency?

Kind regards,
The Travel Desk
```

All names and enquiries in `samples/` are fictional.

---

Built with [Claude Code](https://claude.com/claude-code).
