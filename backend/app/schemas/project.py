"""Project and project-file schemas."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ProjectStatus, TaskPriority, TaskStatus


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=5_000)
    language: str = Field(default="", max_length=40)
    repository_url: str | None = Field(default=None, max_length=500)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5_000)
    language: str | None = Field(default=None, max_length=40)
    status: ProjectStatus | None = None
    repository_url: str | None = Field(default=None, max_length=500)


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str
    language: str
    status: str
    repository_url: str | None
    created_at: datetime
    updated_at: datetime
    file_count: int = 0
    task_count: int = 0


class ProjectFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    relative_path: str
    content_type: str
    size_bytes: int
    sha256: str
    truncated: bool
    created_at: datetime


class ProjectFileDetail(ProjectFileOut):
    content: str


class ApplyDiffRequest(BaseModel):
    diff: str = Field(min_length=1, max_length=1_000_000)
    # When true, only report whether the patch applies; do not write.
    dry_run: bool = False


class ApplyDiffResult(BaseModel):
    applied: bool
    filename: str
    added_lines: int
    removed_lines: int
    new_sha256: str | None = None
    preview: str


class ContextPreview(BaseModel):
    query: str
    files: list[dict[str, str]]
    total_chars: int


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=10_000)
    status: TaskStatus = TaskStatus.TODO
    priority: TaskPriority = TaskPriority.MEDIUM


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=10_000)
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    position: int | None = Field(default=None, ge=0)


class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    description: str
    status: str
    priority: str
    position: int
    created_at: datetime
    updated_at: datetime
