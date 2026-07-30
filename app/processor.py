from __future__ import annotations

import json
import logging
import uuid
from typing import Any, Awaitable, Callable, Protocol

from app.conversation import select_current_exchange, should_analyze_message
from app.database import Database, StoredMessage
from app.reply import ReplyMode, build_reply, resolve_reply_mode

logger = logging.getLogger(__name__)


class AgentResultLike(Protocol):
    answer_payload: Any


class AnalysisAgentLike(Protocol):
    async def solve(
        self,
        *,
        run_id: str,
        messages: list[StoredMessage],
    ) -> AgentResultLike: ...


class ProcessingSettings(Protocol):
    public_base_url: str
    reply_mode: ReplyMode
    history_limit: int
    conversation_gap_minutes: int
    skip_context_only_turns: bool
    max_reply_chars: int


class MessageProcessor:
    """Framework-independent message processing and run logging."""

    def __init__(
        self,
        *,
        settings: ProcessingSettings,
        database: Database,
        agent: AnalysisAgentLike,
    ) -> None:
        self.settings = settings
        self.database = database
        self.agent = agent

    async def process_message(
        self,
        *,
        chat_id: int,
        user_id: int,
        message_id: int,
        text: str,
        send_reply: Callable[[str], Awaitable[None]],
    ) -> None:
        run_id = uuid.uuid4().hex
        log_url = f"{self.settings.public_base_url}/logs/{run_id}.jsonl"
        mode = resolve_reply_mode(self.settings.reply_mode, text)

        await self.database.add_message(
            chat_id=chat_id,
            user_id=user_id,
            message_id=message_id,
            text=text,
        )
        await self.database.create_run(
            run_id=run_id,
            chat_id=chat_id,
            user_id=user_id,
            message_id=message_id,
        )
        try:
            recent_history = await self.database.recent_messages(
                chat_id=chat_id,
                limit=self.settings.history_limit,
            )
            history = select_current_exchange(
                recent_history,
                gap_minutes=self.settings.conversation_gap_minutes,
            )
            mode = resolve_reply_mode(
                self.settings.reply_mode,
                "\n".join(item.text for item in history),
            )
            await self.database.append_event(
                run_id=run_id,
                event={
                    "event": "run_started",
                    "run_id": run_id,
                    "reply_mode": mode,
                    "input": text,
                },
            )
            await self.database.append_event(
                run_id=run_id,
                event={
                    "event": "conversation_context",
                    "recent_messages_considered": len(recent_history),
                    "selected_messages": len(history),
                    "messages": [
                        {
                            "message_id": item.message_id,
                            "text": item.text,
                            "created_at": item.created_at,
                        }
                        for item in history
                    ],
                },
            )
            if self.settings.skip_context_only_turns and not should_analyze_message(text):
                answer_payload: Any = {"acknowledged": True}
                await self.database.append_event(
                    run_id=run_id,
                    event={"event": "context_turn_acknowledged"},
                )
            else:
                result = await self.agent.solve(run_id=run_id, messages=history)
                answer_payload = result.answer_payload

            reply_text = build_reply(
                answer_payload=answer_payload,
                log_url=log_url,
                mode=mode,
            )
            if len(reply_text) > self.settings.max_reply_chars:
                raise ValueError(
                    f"JSON reply is {len(reply_text)} chars, exceeding Telegram limit"
                )

            await self.database.append_event(
                run_id=run_id,
                event={
                    "event": "final_reply",
                    "reply": json.loads(reply_text),
                    "reply_chars": len(reply_text),
                },
            )
            await self.database.finish_run(run_id=run_id, status="completed")
        except Exception as exc:
            logger.exception("Run %s failed", run_id)
            await self.database.append_event(
                run_id=run_id,
                event={
                    "event": "run_failed",
                    "error_type": type(exc).__name__,
                    "error": str(exc)[:1000],
                },
            )
            failure_payload = {"error": "analysis_failed"}
            reply_text = build_reply(
                answer_payload=failure_payload,
                log_url=log_url,
                mode=mode,
            )
            await self.database.append_event(
                run_id=run_id,
                event={"event": "final_reply", "reply": json.loads(reply_text)},
            )
            await self.database.finish_run(run_id=run_id, status="failed")

        await send_reply(reply_text)
