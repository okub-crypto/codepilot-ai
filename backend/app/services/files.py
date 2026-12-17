"""Safe file uploads for project context.

Uploads are stored outside the application tree, never executed, and only
decoded as text. Anything binary, oversized or with a disallowed extension is
rejected before it reaches storage.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import BadRequestError, PayloadTooLargeError, UnsupportedMediaTypeError
from app.models.project import ProjectFile

logger = logging.getLogger(__name__)

# Text-only allowlist. This is an allowlist, not a denylist, so unknown binary
# formats cannot slip through.
ALLOWED_EXTENSIONS: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".js": "javascript",
    ".jsx": "jsx",
    ".mjs": "javascript",
    ".json": "json",
    ".md": "markdown",
    ".txt": "text",
    ".rst": "rst",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".toml": "toml",
    ".ini": "ini",
    ".cfg": "ini",
    ".sql": "sql",
    ".css": "css",
    ".scss": "scss",
    ".html": "html",
    ".xml": "xml",
    ".svg": "svg",
    ".sh": "bash",
    ".bash": "bash",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".kt": "kotlin",
    ".rb": "ruby",
    ".php": "php",
    ".swift": "swift",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".hpp": "cpp",
    ".cs": "csharp",
    ".tf": "hcl",
    ".graphql": "graphql",
    ".proto": "protobuf",
    ".dockerfile": "dockerfile",
    ".gitignore": "text",
    ".editorconfig": "ini",
}

# Extracted text kept for context injection. Larger files are truncated.
MAX_EXTRACTED_CHARS = 200_000


def language_for(filename: str) -> str:
    name = Path(filename).name.lower()
    if name in {"dockerfile", "makefile"}:
        return name
    return ALLOWED_EXTENSIONS.get(Path(name).suffix.lower(), "text")


def _validate_name(filename: str) -> str:
    # Strip any directory component: a client must not choose the storage path.
    name = Path(filename).name.strip()
    if not name or name in {".", ".."}:
        raise BadRequestError("A filename is required.")
    if len(name) > 255:
        raise BadRequestError("The filename is too long.")
    return name


def _validate_extension(filename: str) -> None:
    suffix = Path(filename).suffix.lower()
    stem = Path(filename).name.lower()
    if stem in {"dockerfile", "makefile"}:
        return
    if suffix not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise UnsupportedMediaTypeError(
            f"Files of type {suffix or '(none)'} are not supported. Allowed: {allowed}"
        )


def decode_text(raw: bytes) -> str:
    """Decode bytes as text, refusing anything that looks binary."""
    if b"\x00" in raw:
        raise UnsupportedMediaTypeError("That file appears to be binary, not text.")
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnsupportedMediaTypeError("That file could not be decoded as text.")


def _storage_path(storage_key: str) -> Path:
    return get_settings().UPLOAD_DIR / storage_key


async def store_upload(
    db: AsyncSession,
    *,
    project_id: uuid.UUID,
    user_id: uuid.UUID,
    upload: UploadFile,
    relative_path: str = "",
) -> ProjectFile:
    settings = get_settings()
    filename = _validate_name(upload.filename or "")
    _validate_extension(filename)

    # Read in one bounded pass so a huge upload cannot exhaust memory.
    raw = await upload.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(raw) > settings.MAX_UPLOAD_BYTES:
        raise PayloadTooLargeError(
            f"Files must be {settings.MAX_UPLOAD_BYTES // 1000} KB or smaller."
        )
    if not raw:
        raise BadRequestError("The file is empty.")

    text = decode_text(raw)
    truncated = len(text) > MAX_EXTRACTED_CHARS
    if truncated:
        text = text[:MAX_EXTRACTED_CHARS]

    digest = hashlib.sha256(raw).hexdigest()
    storage_key = f"{user_id}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"
    destination = _storage_path(storage_key)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(raw)

    record = ProjectFile(
        project_id=project_id,
        uploaded_by_id=user_id,
        filename=filename,
        relative_path=relative_path[:500],
        content_type=upload.content_type or "text/plain",
        size_bytes=len(raw),
        storage_key=storage_key,
        sha256=digest,
        extracted_text=text,
        truncated=truncated,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record


def delete_stored_file(storage_key: str) -> None:
    """Best-effort removal of the bytes behind a ProjectFile row."""
    try:
        _storage_path(storage_key).unlink(missing_ok=True)
    except OSError:
        logger.warning("could not remove stored file key=%s", storage_key)


def read_stored_text(storage_key: str) -> str:
    path = _storage_path(storage_key)
    if not path.is_file():
        raise BadRequestError("The stored file is no longer available.")
    return decode_text(path.read_bytes())


def update_stored_text(storage_key: str, new_text: str) -> tuple[str, int]:
    """Overwrite a stored file with new text. Returns (sha256, size_bytes)."""
    raw = new_text.encode("utf-8")
    if len(raw) > get_settings().MAX_UPLOAD_BYTES:
        raise PayloadTooLargeError("The updated file would exceed the size limit.")
    path = _storage_path(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest(), len(raw)
