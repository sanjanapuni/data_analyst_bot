from __future__ import annotations

import asyncio
import json
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable, TypeVar

T = TypeVar("T")


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class StoredMessage:
    chat_id: int
    user_id: int
    message_id: int
    text: str
    created_at: str


class Database:
    """Small persistent store for Telegram context and public JSONL logs."""

    def __init__(self, path: Path):
        self.path = path
        self._write_lock = asyncio.Lock()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=5000")
        return connection

    async def _run(self, function: Callable[[], T]) -> T:
        return await asyncio.to_thread(function)

    async def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)

        def operation() -> None:
            with self._connect() as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        chat_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        message_id INTEGER NOT NULL,
                        text TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        UNIQUE(chat_id, message_id)
                    );

                    CREATE INDEX IF NOT EXISTS idx_messages_chat_created
                        ON messages(chat_id, id DESC);

                    CREATE TABLE IF NOT EXISTS runs (
                        run_id TEXT PRIMARY KEY,
                        chat_id INTEGER NOT NULL,
                        user_id INTEGER NOT NULL,
                        message_id INTEGER NOT NULL,
                        status TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        completed_at TEXT
                    );

                    CREATE TABLE IF NOT EXISTS run_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id TEXT NOT NULL,
                        sequence INTEGER NOT NULL,
                        event_json TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        UNIQUE(run_id, sequence),
                        FOREIGN KEY(run_id) REFERENCES runs(run_id)
                    );

                    CREATE INDEX IF NOT EXISTS idx_run_events_run_sequence
                        ON run_events(run_id, sequence);
                    """
                )

        await self._run(operation)

    async def add_message(
        self,
        *,
        chat_id: int,
        user_id: int,
        message_id: int,
        text: str,
    ) -> None:
        def operation() -> None:
            with self._connect() as db:
                db.execute(
                    """
                    INSERT OR IGNORE INTO messages
                        (chat_id, user_id, message_id, text, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (chat_id, user_id, message_id, text, utc_now_iso()),
                )

        async with self._write_lock:
            await self._run(operation)

    async def recent_messages(self, *, chat_id: int, limit: int) -> list[StoredMessage]:
        def operation() -> list[StoredMessage]:
            with self._connect() as db:
                rows = db.execute(
                    """
                    SELECT chat_id, user_id, message_id, text, created_at
                    FROM messages
                    WHERE chat_id = ?
                    ORDER BY id DESC
                    LIMIT ?
                    """,
                    (chat_id, limit),
                ).fetchall()
            return [StoredMessage(**dict(row)) for row in reversed(rows)]

        return await self._run(operation)

    async def create_run(
        self,
        *,
        run_id: str,
        chat_id: int,
        user_id: int,
        message_id: int,
    ) -> None:
        def operation() -> None:
            with self._connect() as db:
                db.execute(
                    """
                    INSERT INTO runs
                        (run_id, chat_id, user_id, message_id, status, created_at)
                    VALUES (?, ?, ?, ?, 'running', ?)
                    """,
                    (run_id, chat_id, user_id, message_id, utc_now_iso()),
                )

        async with self._write_lock:
            await self._run(operation)

    async def append_event(self, *, run_id: str, event: dict[str, Any]) -> None:
        enriched = {"timestamp": utc_now_iso(), **event}
        payload = json.dumps(enriched, ensure_ascii=False, separators=(",", ":"))

        def operation() -> None:
            with self._connect() as db:
                row = db.execute(
                    "SELECT COALESCE(MAX(sequence), 0) + 1 FROM run_events WHERE run_id = ?",
                    (run_id,),
                ).fetchone()
                sequence = int(row[0])
                db.execute(
                    """
                    INSERT INTO run_events (run_id, sequence, event_json, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (run_id, sequence, payload, utc_now_iso()),
                )

        async with self._write_lock:
            await self._run(operation)

    async def finish_run(self, *, run_id: str, status: str) -> None:
        def operation() -> None:
            with self._connect() as db:
                db.execute(
                    """
                    UPDATE runs
                    SET status = ?, completed_at = ?
                    WHERE run_id = ?
                    """,
                    (status, utc_now_iso(), run_id),
                )

        async with self._write_lock:
            await self._run(operation)

    async def run_exists(self, *, run_id: str) -> bool:
        def operation() -> bool:
            with self._connect() as db:
                return db.execute(
                    "SELECT 1 FROM runs WHERE run_id = ?", (run_id,)
                ).fetchone() is not None

        return await self._run(operation)

    async def jsonl_for_run(self, *, run_id: str) -> str | None:
        def operation() -> str | None:
            with self._connect() as db:
                exists = db.execute(
                    "SELECT 1 FROM runs WHERE run_id = ?", (run_id,)
                ).fetchone()
                if exists is None:
                    return None
                rows = db.execute(
                    """
                    SELECT event_json
                    FROM run_events
                    WHERE run_id = ?
                    ORDER BY sequence ASC
                    """,
                    (run_id,),
                ).fetchall()
            return "".join(f"{row[0]}\n" for row in rows)

        return await self._run(operation)
