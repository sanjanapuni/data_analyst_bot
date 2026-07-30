from __future__ import annotations

from app.conversation import (
    looks_like_final_request,
    select_current_exchange,
    should_analyze_message,
)
from app.database import StoredMessage


def message(message_id: int, text: str, created_at: str) -> StoredMessage:
    return StoredMessage(
        chat_id=1,
        user_id=2,
        message_id=message_id,
        text=text,
        created_at=created_at,
    )


def test_context_only_turn_is_acknowledged_without_analysis() -> None:
    assert should_analyze_message("Here is the table: A=1, B=2") is False
    assert should_analyze_message("Which row is largest?") is True


def test_final_request_detection() -> None:
    assert looks_like_final_request('Reply with ONLY {"state":"<state>"}') is True
    assert looks_like_final_request("Here is some background data") is False
    assert looks_like_final_request("The return rate was 18%") is False
    assert looks_like_final_request("The log_url field is described below") is False
    assert (
        looks_like_final_request(
            'At the end, reply with {"answer": "<value>"}. Here is context.'
        )
        is False
    )
    assert looks_like_final_request('Reply with ONLY {"answer": "<value>"}') is True


def test_previous_question_is_excluded() -> None:
    messages = [
        message(1, 'Question one. Reply with {"x":1}', "2026-07-27T10:00:00+00:00"),
        message(2, "Context for question two", "2026-07-27T10:00:05+00:00"),
        message(3, 'Now calculate it. Reply with {"y":2}', "2026-07-27T10:00:10+00:00"),
    ]
    selected = select_current_exchange(messages, gap_minutes=30)
    assert [item.message_id for item in selected] == [2, 3]


def test_time_gap_starts_new_exchange() -> None:
    messages = [
        message(1, "Old context", "2026-07-27T10:00:00+00:00"),
        message(2, "New context", "2026-07-27T11:00:00+00:00"),
    ]
    selected = select_current_exchange(messages, gap_minutes=30)
    assert [item.message_id for item in selected] == [2]
