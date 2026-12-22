from askbot.schemas.chat import ChatMessage
from askbot.services.chat_service import trim_history


def conv(*turns: str) -> list[ChatMessage]:
    """Build history from ``"u:text"`` / ``"a:text"`` shorthand."""
    return [
        ChatMessage(role="user" if t.startswith("u") else "assistant", content=t[2:]) for t in turns
    ]


def roles(history: list[ChatMessage]) -> list[str]:
    return [m.role for m in history]


def test_keeps_only_last_window() -> None:
    history = conv(*[f"{'u' if i % 2 == 0 else 'a'}:{i}" for i in range(15)])
    out = trim_history(history, window=4, max_chars=10_000)
    assert [m.content for m in out] == ["12", "13"]


def test_drops_oldest_to_fit_char_budget() -> None:
    history = conv("u:" + "a" * 50, "a:" + "b" * 50, "u:cc", "a:dd")
    out = trim_history(history, window=10, max_chars=10)
    assert [m.content for m in out] == ["cc", "dd"]


def test_starts_with_user_alternates_and_ends_with_assistant() -> None:
    out = trim_history(
        conv("a:x", "u:1", "u:2", "a:3", "a:4", "u:5", "a:6"), window=10, max_chars=10_000
    )
    assert roles(out)[0] == "user"
    assert roles(out)[-1] == "assistant"
    assert all(a != b for a, b in zip(roles(out), roles(out)[1:], strict=False))


def test_trailing_user_turn_is_dropped() -> None:
    out = trim_history(conv("u:1", "a:2", "u:3"), window=10, max_chars=10_000)
    assert [m.content for m in out] == ["1", "2"]


def test_empty_and_zero_window() -> None:
    assert trim_history([], window=10, max_chars=100) == []
    assert trim_history(conv("u:1", "a:2"), window=0, max_chars=100) == []
