"""Context-window management.

Conversations outgrow a model's window, so history is trimmed to a token budget
before every request. The newest turn is always kept; older turns are dropped
oldest-first and replaced with a single marker message so the model knows
context is missing rather than silently missing it.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.services.llm.base import ChatMessage, estimate_tokens

TRUNCATION_MARKER = (
    "[Earlier messages in this conversation were omitted to fit the model's "
    "context window. Ask the user to repeat anything that is still needed.]"
)


@dataclass(slots=True)
class ContextBudget:
    max_tokens: int
    reserve_for_output: int = 0

    @property
    def available(self) -> int:
        return max(0, self.max_tokens - self.reserve_for_output)


def _total(messages: list[ChatMessage]) -> int:
    return sum(estimate_tokens(m.content) for m in messages)


def fit_history(
    history: list[ChatMessage],
    *,
    budget: ContextBudget,
    reserved_tokens: int = 0,
) -> tuple[list[ChatMessage], bool]:
    """Trim `history` to fit the budget.

    Returns (messages, was_truncated). The final message is always preserved
    even if it alone exceeds the budget, because dropping the user's current
    request would produce a nonsensical answer.
    """
    if not history:
        return [], False

    limit = max(0, budget.available - reserved_tokens)
    if _total(history) <= limit:
        return list(history), False

    # Keep the newest turn, then add older ones while they fit.
    newest = history[-1]
    kept: list[ChatMessage] = []
    running = estimate_tokens(newest.content)

    for message in reversed(history[:-1]):
        cost = estimate_tokens(message.content)
        if running + cost > limit:
            break
        kept.append(message)
        running += cost

    kept.reverse()
    if len(kept) == len(history) - 1:
        # Nothing was actually dropped.
        return kept + [newest], False

    marker = ChatMessage(role="system", content=TRUNCATION_MARKER)
    return [marker, *kept, newest], True


def truncate_text(text: str, *, max_tokens: int) -> tuple[str, bool]:
    """Character-level truncation for injected file content."""
    max_chars = max_tokens * 4
    if len(text) <= max_chars:
        return text, False
    return text[:max_chars] + "\n... [truncated]", True
