#!/usr/bin/env python3
"""Offline smoke test for reply formatting and persistent JSONL logs."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database import Database
from app.reply import build_reply


async def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        db = Database(Path(directory) / "smoke.sqlite3")
        await db.initialize()
        await db.create_run(run_id="smoke", chat_id=1, user_id=1, message_id=1)
        await db.append_event(
            run_id="smoke",
            event={"event": "model_response", "output_text": '{"state":"Assam"}'},
        )
        reply = build_reply(
            answer_payload={"state": "Assam"},
            log_url="https://example.test/logs/smoke.jsonl",
            mode="wrapped",
        )
        await db.append_event(
            run_id="smoke",
            event={"event": "final_reply", "reply": json.loads(reply)},
        )
        await db.finish_run(run_id="smoke", status="completed")
        print(reply)
        print(await db.jsonl_for_run(run_id="smoke"), end="")


if __name__ == "__main__":
    asyncio.run(main())
