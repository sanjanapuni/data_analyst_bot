from __future__ import annotations

import json

import pytest

from app.database import Database


@pytest.mark.asyncio
async def test_database_history_and_jsonl(tmp_path) -> None:
    db = Database(tmp_path / "test.sqlite3")
    await db.initialize()
    await db.add_message(chat_id=1, user_id=2, message_id=10, text="context")
    await db.add_message(chat_id=1, user_id=2, message_id=11, text="question")

    history = await db.recent_messages(chat_id=1, limit=8)
    assert [item.text for item in history] == ["context", "question"]

    await db.create_run(run_id="abc", chat_id=1, user_id=2, message_id=11)
    await db.append_event(run_id="abc", event={"event": "started"})
    await db.append_event(run_id="abc", event={"event": "finished", "answer": 7})
    await db.finish_run(run_id="abc", status="completed")

    jsonl = await db.jsonl_for_run(run_id="abc")
    assert jsonl is not None
    rows = [json.loads(line) for line in jsonl.splitlines()]
    assert [row["event"] for row in rows] == ["started", "finished"]
