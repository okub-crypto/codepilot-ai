"""Context-window budgeting."""

from __future__ import annotations

from app.services.context import ContextBudget, fit_history, truncate_text
from app.services.llm.base import ChatMessage, estimate_tokens


def _history(count: int, size: int = 400) -> list[ChatMessage]:
    return [
        ChatMessage(role="user" if i % 2 == 0 else "assistant", content=f"m{i} " + "x" * size)
        for i in range(count)
    ]


def test_short_history_is_untouched():
    history = _history(3, size=10)
    fitted, truncated = fit_history(history, budget=ContextBudget(max_tokens=10_000))
    assert truncated is False
    assert fitted == history


def test_long_history_is_trimmed_and_marked():
    history = _history(40, size=400)
    fitted, truncated = fit_history(history, budget=ContextBudget(max_tokens=2_000))

    assert truncated is True
    assert fitted[0].role == "system"
    assert "omitted" in fitted[0].content
    # The newest message always survives.
    assert fitted[-1] == history[-1]
    assert len(fitted) < len(history)


def test_newest_message_survives_even_when_oversized():
    history = _history(5, size=10)
    history.append(ChatMessage(role="user", content="y" * 100_000))
    fitted, _ = fit_history(history, budget=ContextBudget(max_tokens=1_000))
    assert fitted[-1].content.startswith("yyy")


def test_output_reservation_reduces_available_budget():
    budget = ContextBudget(max_tokens=1_000, reserve_for_output=400)
    assert budget.available == 600


def test_empty_history():
    fitted, truncated = fit_history([], budget=ContextBudget(max_tokens=100))
    assert fitted == []
    assert truncated is False


def test_truncate_text_marks_truncation():
    text = "a" * 5_000
    result, truncated = truncate_text(text, max_tokens=100)
    assert truncated is True
    assert result.endswith("[truncated]")
    assert len(result) < len(text)


def test_truncate_text_leaves_small_input_alone():
    result, truncated = truncate_text("short", max_tokens=100)
    assert truncated is False
    assert result == "short"


def test_estimate_tokens_is_monotonic():
    assert estimate_tokens("") == 0
    assert estimate_tokens("hello") < estimate_tokens("hello " * 100)
