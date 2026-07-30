from __future__ import annotations

import re
from datetime import datetime

from app.database import StoredMessage

OUTPUT_INSTRUCTION_RE = re.compile(
    r"(?:"
    r"reply\s+with|respond\s+with|answer\s+with|"
    r"return\s+(?:only\s+)?(?:a\s+)?(?:json|the\s+answer|\{|\[)|"
    r"reply\s+only|respond\s+only|output\s+only"
    r")",
    re.IGNORECASE,
)
QUESTION_START_RE = re.compile(
    r"^\s*(?:which|what|who|where|when|why|how|calculate|compute|find|determine|"
    r"estimate|forecast|analy[sz]e|compare|identify|list|rank|summari[sz]e|question)\b",
    re.IGNORECASE,
)
TASK_SIGNAL_RE = re.compile(
    r"\b(?:which|what|who|where|when|why|how|calculate|compute|find|determine|"
    r"estimate|forecast|analy[sz]e|compare|identify|list|rank|summari[sz]e|question)\b",
    re.IGNORECASE,
)


def looks_like_final_request(text: str) -> bool:
    """Detect an answer request, not a format note embedded in earlier context."""
    stripped = text.strip()
    output_match = OUTPUT_INSTRUCTION_RE.search(stripped)
    if output_match is None:
        return False
    return bool(
        "?" in stripped
        or TASK_SIGNAL_RE.search(stripped)
        or OUTPUT_INSTRUCTION_RE.match(stripped)
    )


def should_analyze_message(text: str) -> bool:
    """Distinguish a question/final instruction from a pure context-setting turn."""
    stripped = text.strip()
    return bool(
        looks_like_final_request(stripped)
        or "?" in stripped
        or QUESTION_START_RE.search(stripped)
    )


def _seconds_between(earlier: StoredMessage, later: StoredMessage) -> float:
    try:
        earlier_dt = datetime.fromisoformat(earlier.created_at)
        later_dt = datetime.fromisoformat(later.created_at)
    except ValueError:
        return 0.0
    return max(0.0, (later_dt - earlier_dt).total_seconds())


def select_current_exchange(
    messages: list[StoredMessage],
    *,
    gap_minutes: int,
) -> list[StoredMessage]:
    """Return only messages likely belonging to the current grading exchange.

    A prior message that explicitly requested a final JSON reply is treated as the
    end of the previous question. A long time gap is a secondary boundary.
    """
    if len(messages) <= 1:
        return messages

    start = 0
    gap_seconds = gap_minutes * 60
    for index in range(1, len(messages)):
        if _seconds_between(messages[index - 1], messages[index]) > gap_seconds:
            start = index

    # The latest message belongs to the current exchange. A prior final-answer
    # request marks the end of an earlier exchange, even if questions are sent
    # immediately one after another by a local one-student grader run.
    for index in range(len(messages) - 2, start - 1, -1):
        if looks_like_final_request(messages[index].text):
            start = index + 1
            break

    return messages[start:]
