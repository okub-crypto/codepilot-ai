"""Execution request/response models."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ExecutionRequest(BaseModel):
    language: str = Field(default="python", max_length=32)
    files: dict[str, str] = Field(
        description="Relative path -> file contents. Paths are validated server-side.",
    )
    command: list[str] | None = Field(
        default=None,
        description="Optional argv override. Runs inside the sandbox, never in the API.",
    )
    stdin: str | None = None
    project_id: uuid.UUID | None = None


class ExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    language: str
    status: str
    exit_code: int | None = None
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0
    output_truncated: bool = False
    project_id: uuid.UUID | None = None
    created_at: datetime
