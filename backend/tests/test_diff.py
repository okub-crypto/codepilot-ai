"""Unified diff generation and strict application."""

from __future__ import annotations

import pytest

from app.core.errors import BadRequestError
from app.services.diff import apply_unified_diff, generate_unified_diff, summarise_diff

ORIGINAL = """def add(a, b):
    return a + b


def subtract(a, b):
    return a - b
"""

UPDATED = """def add(a, b):
    return a + b


def subtract(a, b):
    return a - b


def multiply(a, b):
    return a * b
"""


def test_roundtrip_applies_cleanly():
    diff = generate_unified_diff(ORIGINAL, UPDATED, filename="maths.py")
    assert diff
    assert apply_unified_diff(ORIGINAL, diff) == UPDATED


def test_identical_content_produces_no_diff():
    assert generate_unified_diff(ORIGINAL, ORIGINAL) == ""


def test_modification_roundtrip():
    updated = ORIGINAL.replace("return a - b", "return b - a")
    diff = generate_unified_diff(ORIGINAL, updated)
    assert apply_unified_diff(ORIGINAL, diff) == updated


def test_deletion_roundtrip():
    # Drop the subtract function entirely.
    marker = "\n\ndef subtract(a, b):\n    return a - b\n"
    updated = ORIGINAL.replace(marker, "")
    diff = generate_unified_diff(ORIGINAL, updated)
    assert apply_unified_diff(ORIGINAL, diff) == updated


def test_mismatched_context_is_rejected():
    diff = generate_unified_diff(ORIGINAL, UPDATED)
    # Tamper with a line that appears inside the diff's context window.
    tampered_source = ORIGINAL.replace("return a - b", "return a - b  # changed")
    with pytest.raises(BadRequestError):
        apply_unified_diff(tampered_source, diff)


def test_diff_without_hunks_is_rejected():
    with pytest.raises(BadRequestError):
        apply_unified_diff(ORIGINAL, "--- a/x\n+++ b/x\n")


def test_summarise_diff_counts_lines():
    diff = generate_unified_diff(ORIGINAL, UPDATED)
    counts = summarise_diff(diff)
    assert counts["added"] == 4
    assert counts["removed"] == 0
