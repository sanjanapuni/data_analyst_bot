from __future__ import annotations

import json

import pytest

from app.reply import build_reply, parse_json_object, resolve_reply_mode


def test_parse_json_object() -> None:
    assert parse_json_object('{"state":"Assam"}') == {"state": "Assam"}


def test_parse_fenced_json_object() -> None:
    assert parse_json_object('```json\n{"value":3}\n```') == {"value": 3}


def test_parse_rejects_non_object() -> None:
    with pytest.raises(ValueError):
        parse_json_object("[1,2,3]")


def test_auto_mode_detects_new_envelope() -> None:
    prompt = 'Reply with {"answer":{"state":"<state>"},"log_url":"<url>"}'
    assert resolve_reply_mode("auto", prompt) == "wrapped"


def test_auto_mode_supports_public_harness_legacy_shape() -> None:
    prompt = 'Reply with ONLY {"state":"<state>"}'
    assert resolve_reply_mode("auto", prompt) == "answer_only"


def test_wrapped_reply_is_compact_json() -> None:
    raw = build_reply(
        answer_payload={"state": "Assam"},
        log_url="https://bot.test/logs/abc.jsonl",
        mode="wrapped",
    )
    assert raw == '{"answer":{"state":"Assam"},"log_url":"https://bot.test/logs/abc.jsonl"}'
    assert json.loads(raw)["answer"]["state"] == "Assam"


def test_wrapped_reply_supports_scalar_answer() -> None:
    raw = build_reply(
        answer_payload=42,
        log_url="https://bot.test/logs/abc.jsonl",
        mode="wrapped",
    )
    assert json.loads(raw) == {
        "answer": 42,
        "log_url": "https://bot.test/logs/abc.jsonl",
    }
