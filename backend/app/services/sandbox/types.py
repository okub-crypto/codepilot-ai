"""Request/result types and the input validation that guards the runner."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.core.errors import BadRequestError, PayloadTooLargeError

# Languages map to a fixed image. The client never names an image.
LANGUAGE_COMMANDS: dict[str, list[str]] = {
    "python": ["python", "/work/main.py"],
    "bash": ["bash", "/work/main.sh"],
}

_SAFE_PATH = re.compile(r"^[A-Za-z0-9._/-]{1,120}$")


@dataclass(slots=True)
class SandboxRequest:
    language: str
    files: dict[str, str]
    command: list[str] | None = None
    stdin: str | None = None


@dataclass(slots=True)
class SandboxResult:
    status: str
    exit_code: int | None
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0
    truncated: bool = False
    timed_out: bool = False
    meta: dict[str, object] = field(default_factory=dict)


def validate_files(
    files: dict[str, str], *, max_files: int, max_file_bytes: int, max_payload_bytes: int
) -> dict[str, str]:
    """Reject anything that could escape the sandbox working directory."""
    if not files:
        raise BadRequestError("At least one file is required.")
    if len(files) > max_files:
        raise BadRequestError(f"At most {max_files} files may be submitted.")

    total = 0
    for path, content in files.items():
        if not _SAFE_PATH.match(path):
            raise BadRequestError(f"Invalid file path: {path!r}.")
        if path.startswith("/") or "\\" in path:
            raise BadRequestError(f"File paths must be relative: {path!r}.")
        parts = path.split("/")
        if any(part in ("..", ".", "") for part in parts):
            raise BadRequestError(f"Path traversal is not allowed: {path!r}.")
        if len(parts) > 6:
            raise BadRequestError("File path is nested too deeply.")
        size = len(content.encode("utf-8"))
        if size > max_file_bytes:
            raise PayloadTooLargeError(f"{path} exceeds {max_file_bytes} bytes.")
        total += size

    if total > max_payload_bytes:
        raise PayloadTooLargeError(f"Submitted files exceed {max_payload_bytes} bytes.")
    return files
