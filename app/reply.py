from __future__ import annotations

import json
import re
from typing import Any, Literal

ReplyMode = Literal["auto", "wrapped", "answer_only"]


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a model response as exactly one JSON object.

    The fallback handles accidental fenced output while still rejecting prose.
    """
    stripped = text.strip()
    try:
        value = json.loads(stripped)
    except json.JSONDecodeError:
        fence_match = re.fullmatch(r"```(?:json)?\s*(\{.*\})\s*```", stripped, re.DOTALL)
        if not fence_match:
            raise
        value = json.loads(fence_match.group(1))

    if not isinstance(value, dict):
        raise ValueError("model output must be a JSON object")
    return value


def prompt_requests_envelope(message: str) -> bool:
    lower = message.lower()
    if "log_url" not in lower:
        return False
    # The assignment may name the two keys in prose or show them in a JSON template.
    return bool(re.search(r"\banswer\b", lower))


def resolve_reply_mode(
    configured: ReplyMode,
    latest_message: str,
) -> Literal["wrapped", "answer_only"]:
    if configured == "wrapped":
        return "wrapped"
    if configured == "answer_only":
        return "answer_only"
    return "wrapped" if prompt_requests_envelope(latest_message) else "answer_only"


def build_reply(
    *,
    answer_payload: Any,
    log_url: str,
    mode: Literal["wrapped", "answer_only"],
) -> str:
    body: Any
    if mode == "wrapped":
        body = {"answer": answer_payload, "log_url": log_url}
    else:
        body = answer_payload
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
