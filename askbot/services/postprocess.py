"""Persona layer 3: clean up replies and enforce a hard length cap."""

import re

from askbot.providers.base import LLMResult

EMPTY_REPLY = "Sorry, I couldn't come up with an answer. Could you rephrase?"
BLOCKED_REPLY = "Sorry, I can't help with that one."
ELLIPSIS = "…"

_BLANK_LINES = re.compile(r"\n{3,}")
_SENTENCE_END = re.compile(r"[.!?。！？][\"')\]]*(?=\s|$)")
_MIN_KEEP_RATIO = 0.4  # don't cut back past this fraction of the allowed length


def _cut_to_sentence(text: str, limit: int) -> str:
    """Trim ``text`` to at most ``limit`` chars, preferring a sentence, then a word boundary."""
    window = text[:limit]
    ends = [m.end() for m in _SENTENCE_END.finditer(window)]
    if ends and ends[-1] >= limit * _MIN_KEEP_RATIO:
        return window[: ends[-1]].rstrip()
    if len(text) > limit and not text[limit].isspace():
        boundary = window.rfind(" ")
        if boundary >= limit * _MIN_KEEP_RATIO:
            window = window[:boundary]
    return window.rstrip()


def finalize_reply(result: LLMResult, max_chars: int) -> str:
    """Turn a provider result into the text shown to the user."""
    if result.blocked:
        return BLOCKED_REPLY
    text = _BLANK_LINES.sub("\n\n", result.text.strip())
    if not text:
        return EMPTY_REPLY
    if len(text) > max_chars or result.truncated:
        limit = min(len(text), max_chars - len(ELLIPSIS))
        text = _cut_to_sentence(text, limit) + ELLIPSIS
    return text
