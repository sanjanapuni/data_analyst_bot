from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

import pytest

from app.database import Database
from app.processor import MessageProcessor


class FakeAgent:
    def __init__(self) -> None:
        self.received_messages = []

    async def solve(self, *, run_id: str, messages):
        del run_id
        self.received_messages = messages
        return SimpleNamespace(answer_payload={"sum": 6})


def settings(tmp_path: Path) -> SimpleNamespace:
    return SimpleNamespace(
        public_base_url="https://bot.example",
        reply_mode="auto",
        history_limit=12,
        conversation_gap_minutes=30,
        skip_context_only_turns=True,
        max_reply_chars=4096,
        data_dir=tmp_path,
    )


@pytest.mark.asyncio
async def test_two_turn_exchange_produces_exact_json_and_log(tmp_path: Path) -> None:
    database = Database(tmp_path / "bot.sqlite3")
    await database.initialize()
    agent = FakeAgent()

    processor = MessageProcessor(
        settings=settings(tmp_path),
        database=database,
        agent=agent,
    )

    replies: list[str] = []

    async def capture_reply(text: str) -> None:
        replies.append(text)

    await processor.process_message(
        chat_id=10,
        user_id=20,
        message_id=1,
        text="Here are the values: 1, 2, and 3.",
        send_reply=capture_reply,
    )
    assert replies[-1] == '{"acknowledged":true}'

    await processor.process_message(
        chat_id=10,
        user_id=20,
        message_id=2,
        text=(
            "What is their sum? Reply with ONLY this JSON object: "
            '{"answer":{"sum":"<number>"},"log_url":"<url>"}'
        ),
        send_reply=capture_reply,
    )

    parsed = json.loads(replies[-1])
    assert parsed["answer"] == {"sum": 6}
    assert [item.text for item in agent.received_messages] == [
        "Here are the values: 1, 2, and 3.",
        (
            "What is their sum? Reply with ONLY this JSON object: "
            '{"answer":{"sum":"<number>"},"log_url":"<url>"}'
        ),
    ]

    run_id = Path(urlparse(parsed["log_url"]).path).stem
    jsonl = await database.jsonl_for_run(run_id=run_id)
    assert jsonl is not None
    events = [json.loads(line) for line in jsonl.splitlines()]
    assert events[-1]["event"] == "final_reply"
    assert events[-1]["reply"] == parsed


@pytest.mark.asyncio
async def test_envelope_instruction_can_appear_in_context_turn(tmp_path: Path) -> None:
    database = Database(tmp_path / "bot.sqlite3")
    await database.initialize()
    agent = FakeAgent()
    processor = MessageProcessor(
        settings=settings(tmp_path),
        database=database,
        agent=agent,
    )
    replies: list[str] = []

    async def capture_reply(text: str) -> None:
        replies.append(text)

    await processor.process_message(
        chat_id=11,
        user_id=21,
        message_id=1,
        text=(
            'At the end, reply with {"answer":{"sum":"<number>"},'
            '"log_url":"<url>"}. Values: 1, 2, 3.'
        ),
        send_reply=capture_reply,
    )
    await processor.process_message(
        chat_id=11,
        user_id=21,
        message_id=2,
        text="What is their sum?",
        send_reply=capture_reply,
    )

    parsed = json.loads(replies[-1])
    assert parsed["answer"] == {"sum": 6}
    assert parsed["log_url"].startswith("https://bot.example/logs/")
