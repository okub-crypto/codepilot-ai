"""Unified-diff generation and strict application.

The applier is intentionally strict: if a hunk's context does not match the
current file, it fails rather than guessing. A silently mis-applied patch to a
user's source file is far worse than a rejected one.
"""

from __future__ import annotations

import difflib
import re

from app.core.errors import BadRequestError

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def generate_unified_diff(
    original: str, updated: str, *, filename: str = "file", context_lines: int = 3
) -> str:
    """Return a unified diff, or an empty string when the content is unchanged."""
    original_lines = original.splitlines(keepends=True)
    updated_lines = updated.splitlines(keepends=True)

    diff = list(
        difflib.unified_diff(
            original_lines,
            updated_lines,
            fromfile=f"a/{filename}",
            tofile=f"b/{filename}",
            n=context_lines,
        )
    )
    if not diff:
        return ""
    # Normalise trailing newlines so the patch ends cleanly.
    text = "".join(diff)
    return text if text.endswith("\n") else text + "\n"


def _parse_hunks(diff_text: str) -> list[tuple[int, int, list[str]]]:
    """Parse `@@` hunks into (old_start, old_count, lines)."""
    hunks: list[tuple[int, int, list[str]]] = []
    current_start: int | None = None
    current_count = 0
    current_lines: list[str] = []

    for raw in diff_text.splitlines():
        match = _HUNK_RE.match(raw)
        if match:
            if current_start is not None:
                hunks.append((current_start, current_count, current_lines))
            current_start = int(match.group(1))
            current_count = int(match.group(2) or 1)
            current_lines = []
            continue
        if current_start is None:
            continue  # file headers
        if raw.startswith(("+++", "---")):
            continue
        current_lines.append(raw)

    if current_start is not None:
        hunks.append((current_start, current_count, current_lines))

    if not hunks:
        raise BadRequestError("The patch contains no hunks.")
    return hunks


def apply_unified_diff(original: str, diff_text: str) -> str:
    """Apply a unified diff to `original`, raising if it does not apply cleanly."""
    original_lines = original.splitlines()
    hunks = _parse_hunks(diff_text)

    result: list[str] = []
    cursor = 0  # 0-based index into original_lines

    for old_start, _old_count, lines in sorted(hunks, key=lambda h: h[0]):
        # Unified diff line numbers are 1-based; a hunk starting at line 1 with
        # an empty old range means "insert before line 1".
        target = max(0, old_start - 1)

        if target < cursor:
            raise BadRequestError("The patch hunks overlap or are out of order.")
        if target > len(original_lines):
            raise BadRequestError("The patch refers to lines past the end of the file.")

        result.extend(original_lines[cursor:target])
        cursor = target

        for line in lines:
            if line.startswith("\\"):
                continue  # "\ No newline at end of file"
            if not line:
                # An empty line in a hunk is a blank context line.
                marker, content = " ", ""
            else:
                marker, content = line[0], line[1:]

            if marker == " ":
                if cursor >= len(original_lines) or original_lines[cursor] != content:
                    raise BadRequestError(
                        "The patch does not match the current file contents."
                    )
                result.append(content)
                cursor += 1
            elif marker == "-":
                if cursor >= len(original_lines) or original_lines[cursor] != content:
                    raise BadRequestError(
                        "The patch does not match the current file contents."
                    )
                cursor += 1
            elif marker == "+":
                result.append(content)
            else:
                raise BadRequestError(f"Unsupported patch line: {line[:20]!r}")

    result.extend(original_lines[cursor:])
    return "\n".join(result) + ("\n" if original.endswith("\n") or not original else "")


def summarise_diff(diff_text: str) -> dict[str, int]:
    """Count added/removed lines so the UI can show a compact summary."""
    added = removed = 0
    for line in diff_text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            added += 1
        elif line.startswith("-") and not line.startswith("---"):
            removed += 1
    return {"added": added, "removed": removed}
