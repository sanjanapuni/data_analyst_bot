# Data Analyst Telegram Bot

A production-oriented Telegram bot that uses an OpenAI reasoning model as a data-analysis agent. It can search public sources, run Python in hosted Code Interpreter, analyze inline data, ingest direct public dataset URLs, maintain short multi-turn context, and expose every run as public JSONL.

## Output contract

The assignment format is:

```json
{"answer":{"state":"Assam"},"log_url":"https://your-host/logs/<run-id>.jsonl"}
```

The bot sends a compact JSON object with no Markdown or surrounding prose.

`REPLY_MODE=auto` is the recommended setting. It supports both:

- the newer assignment envelope when the incoming prompt explicitly requests `answer` and `log_url`;
- the current public grading repository's legacy answer-only sample, such as `{"state":"Assam"}`.

Set `REPLY_MODE=wrapped` to force the assignment envelope for every message.

## How it works

1. Telegram long polling receives a plain-text message.
2. The message is persisted in SQLite. Previous final-answer requests and long time gaps define exchange boundaries, preventing an earlier grading question from leaking into the next one.
3. Direct links ending in common dataset extensions are securely prefetched, uploaded temporarily as OpenAI user-data files, and automatically made available inside the Code Interpreter container.
4. The Responses API can use `web_search` and `code_interpreter` to solve the question.
5. The model returns only the requested answer payload as JSON.
6. The bot adds the public run-log URL when required and sends exactly one JSON object.
7. `/logs/<run-id>.jsonl` serves the run events as wget-able NDJSON.

The public grading pipeline sends every message in a multi-turn question one at a time and waits for a reply after each message, while grading the last reply. This bot immediately acknowledges obvious context-only turns as JSON, then carries those inbound messages into the final analysis.

## Prerequisites

- Python 3.11+
- A Telegram bot token from `@BotFather`; the username must end in `bot`
- An OpenAI API key with access to the configured model and hosted tools
- A public deployment with a persistent volume mounted at `/data`

## Local setup

```bash
cp .env.example .env
# Edit .env

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
python scripts/local_smoke.py
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

For local Telegram testing, expose port 8000 with a tunnel and set `PUBLIC_BASE_URL` to that HTTPS origin. Telegram itself uses long polling, so the tunnel is needed only for the public `log_url`.

## Environment variables

| Variable | Required | Purpose |
|---|---:|---|
| `TELEGRAM_BOT_TOKEN` | Yes | BotFather token |
| `OPENAI_API_KEY` | Yes | OpenAI server API key |
| `PUBLIC_BASE_URL` | Yes | Public origin used in `log_url` |
| `OPENAI_MODEL` | No | Defaults to `gpt-5.5` |
| `OPENAI_REASONING_EFFORT` | No | Defaults to `medium` |
| `REPLY_MODE` | No | `auto`, `wrapped`, or `answer_only` |
| `DATA_DIR` | No | Persistent directory, recommended `/data` |
| `CONVERSATION_GAP_MINUTES` | No | Secondary boundary between grading exchanges |
| `SKIP_CONTEXT_ONLY_TURNS` | No | Instantly acknowledges pure context turns |
| `ALLOWED_USER_IDS` | No | Comma-separated Telegram numeric user IDs |
| `ENABLE_WEB_SEARCH` | No | Enables hosted web search |
| `ENABLE_CODE_INTERPRETER` | No | Enables hosted Python analysis |
| `PREFETCH_DATASET_URLS` | No | Uploads direct public dataset links |

See `.env.example` for all controls.

## Deploy on Railway

1. Push this directory to a public GitHub repository.
2. Create a Railway project from that repository.
3. Add a persistent volume and mount it at `/data`.
4. Add the required environment variables from `.env.example`.
5. Generate a public Railway domain.
6. Set `PUBLIC_BASE_URL` to that exact HTTPS domain and redeploy.
7. Open `/healthz` and confirm `{"status":"ok"}`.
8. Message the Telegram bot and wget the returned `log_url`.

Use a plan that does not sleep during the grading window. A sleeping service can miss Telegram updates or make the log URL unavailable.

## Deploy on Render

`render.yaml` provisions a paid Starter web service and a 1 GB persistent disk. Create a Blueprint from the repository, add the three secret variables, then set `PUBLIC_BASE_URL` to the generated Render HTTPS origin. Do not use a service tier that sleeps during grading.

## Test with the public grader

The grading repository is:

```text
https://github.com/Jivraj-18/tds-p1-t2-2026-telegram-bot
```

Clone it separately and follow its README. Put your public repository URL and Telegram username into a one-row `students.csv`. Add your own questions to `evals/questions.json`, run `generate.py`, `collect.py`, and `grade.py`.

Because the currently published sample expects an answer-only object, keep `REPLY_MODE=auto` while testing it. For custom questions that mirror the assignment, ask explicitly for:

```json
{"answer": {"your_key": "<value>"}, "log_url": "<public wget-able URL>"}
```

## Pre-submission checks

```bash
curl -fsS https://YOUR-HOST/healthz
wget -qO- https://YOUR-HOST/logs/A_REAL_RUN_ID.jsonl
```

Then verify:

- the Telegram username ends in `bot`;
- the GitHub repository is public;
- secrets and `.env` are not committed;
- the service does not sleep during grading;
- `/data` is persistent;
- the final Telegram reply parses with `json.loads` and contains no extra text;
- the returned `log_url` is public without cookies or authentication;
- the bot is not running simultaneously on a second machine with the same token.

## Security notes

- Dataset prefetch blocks private, loopback, link-local, multicast, reserved, and unspecified IP addresses to reduce SSRF risk.
- The container entrypoint fixes mounted-volume ownership before dropping privileges to the non-root `bot` user.
- Downloads are size-limited and redirect targets are revalidated.
- Uploaded OpenAI files are deleted after each run.
- Logs intentionally exclude API keys and Telegram bot tokens.
- Set `ALLOWED_USER_IDS` after learning the grader's user ID only if the grading account is guaranteed not to change; otherwise leave it empty.
