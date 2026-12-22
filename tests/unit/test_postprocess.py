from askbot.services.postprocess import BLOCKED_REPLY, EMPTY_REPLY, finalize_reply
from tests.conftest import ok


def test_strips_whitespace_and_collapses_blank_lines() -> None:
    assert finalize_reply(ok("  a\n\n\n\n\nb  "), 1500) == "a\n\nb"


def test_empty_reply_gets_fallback() -> None:
    assert finalize_reply(ok("   "), 1500) == EMPTY_REPLY


def test_blocked_reply_is_friendly_decline() -> None:
    assert finalize_reply(ok("", blocked=True), 1500) == BLOCKED_REPLY


def test_long_reply_is_cut_at_last_full_sentence() -> None:
    text = "First sentence. Second sentence. Third sentence goes on and on"
    out = finalize_reply(ok(text), 40)
    assert out == "First sentence. Second sentence.…"
    assert len(out) <= 40


def test_cap_is_hard_even_without_sentence_ends() -> None:
    out = finalize_reply(ok("word " * 100), 50)
    assert len(out) <= 50
    assert out.endswith("…")


def test_unbroken_text_is_still_capped() -> None:
    assert len(finalize_reply(ok("x" * 500), 100)) <= 100


def test_truncated_flag_adds_ellipsis_even_when_short() -> None:
    assert finalize_reply(ok("Half an ans", truncated=True), 1500).endswith("…")


def test_short_complete_reply_is_untouched() -> None:
    assert finalize_reply(ok("Short and sweet."), 1500) == "Short and sweet."
