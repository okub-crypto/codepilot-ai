"""Projects and the files that provide AI context."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, File, Form, Query, Request, UploadFile, status

from app.api.deps import CurrentUser, DbSession, VerifiedUser, rate_limit
from app.core.config import get_settings
from app.schemas.project import (
    ApplyDiffRequest,
    ApplyDiffResult,
    ContextPreview,
    ProjectCreate,
    ProjectFileDetail,
    ProjectFileOut,
    ProjectOut,
    ProjectUpdate,
    TaskCreate,
    TaskOut,
    TaskUpdate,
)
from app.services.billing import service as billing
from app.services.diff import apply_unified_diff, summarise_diff
from app.services.files import (
    delete_stored_file,
    read_stored_text,
    store_upload,
    update_stored_text,
)
from app.services.projects import ProjectService
from app.services.repo_index import retrieve_project_context

router = APIRouter(prefix="/projects", tags=["projects"])


def _to_out(project, files: int = 0, tasks: int = 0) -> ProjectOut:
    out = ProjectOut.model_validate(project)
    out.file_count = files
    out.task_count = tasks
    return out


@router.get("", response_model=list[ProjectOut], summary="List projects")
async def list_projects(
    user: CurrentUser,
    db: DbSession,
    search: str | None = Query(default=None, max_length=120),
    project_status: str | None = Query(default=None, alias="status", max_length=20),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[ProjectOut]:
    service = ProjectService(db)
    projects = await service.list_for_user(
        user, search=search, status=project_status, limit=limit, offset=offset
    )
    ids = [p.id for p in projects]
    files = await service.file_counts(user, ids)
    tasks = await service.task_counts(user, ids)
    return [_to_out(p, files.get(p.id, 0), tasks.get(p.id, 0)) for p in projects]


@router.post(
    "",
    response_model=ProjectOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a project",
)
async def create_project(payload: ProjectCreate, user: VerifiedUser, db: DbSession) -> ProjectOut:
    await billing.enforce_quota(db, user, "project")
    project = await ProjectService(db).create(
        user,
        name=payload.name,
        description=payload.description,
        language=payload.language,
        repository_url=payload.repository_url,
    )
    return _to_out(project)


@router.get("/{project_id}", response_model=ProjectOut, summary="Get a project")
async def get_project(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ProjectOut:
    service = ProjectService(db)
    project = await service.get_owned(user, project_id)
    files = await service.file_counts(user, [project.id])
    tasks = await service.task_counts(user, [project.id])
    return _to_out(project, files.get(project.id, 0), tasks.get(project.id, 0))


@router.patch("/{project_id}", response_model=ProjectOut, summary="Update a project")
async def update_project(
    project_id: uuid.UUID, payload: ProjectUpdate, user: CurrentUser, db: DbSession
) -> ProjectOut:
    service = ProjectService(db)
    project = await service.get_owned(user, project_id)
    updated = await service.update(
        project,
        name=payload.name.strip() if payload.name else None,
        description=payload.description,
        language=payload.language,
        status=payload.status,
        repository_url=payload.repository_url,
    )
    return _to_out(updated)


@router.delete(
    "/{project_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a project",
)
async def delete_project(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    service = ProjectService(db)
    project = await service.get_owned(user, project_id)
    storage_keys = await service.delete(project)
    for key in storage_keys:
        delete_stored_file(key)


@router.post(
    "/{project_id}/files",
    response_model=ProjectFileOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a text file as project context",
)
async def upload_file(
    project_id: uuid.UUID,
    request: Request,
    user: VerifiedUser,
    db: DbSession,
    file: UploadFile = File(..., description="A text source file."),
    relative_path: str = Form(default=""),
) -> ProjectFileOut:
    settings = get_settings()
    await rate_limit(request, scope="upload", limit=settings.RATE_LIMIT_UPLOAD_PER_MINUTE)
    await ProjectService(db).get_owned(user, project_id)
    record = await store_upload(
        db,
        project_id=project_id,
        user_id=user.id,
        upload=file,
        relative_path=relative_path,
    )
    return ProjectFileOut.model_validate(record)


@router.get(
    "/{project_id}/files", response_model=list[ProjectFileOut], summary="List project files"
)
async def list_files(
    project_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> list[ProjectFileOut]:
    records = await ProjectService(db).list_files(user, project_id)
    return [ProjectFileOut.model_validate(record) for record in records]


@router.get(
    "/{project_id}/files/{file_id}",
    response_model=ProjectFileDetail,
    summary="Read a project file",
)
async def get_file(
    project_id: uuid.UUID, file_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> ProjectFileDetail:
    record = await ProjectService(db).get_file_owned(user, project_id, file_id)
    base = ProjectFileOut.model_validate(record)
    return ProjectFileDetail(**base.model_dump(), content=record.extracted_text or "")


@router.delete(
    "/{project_id}/files/{file_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a project file",
)
async def delete_file(
    project_id: uuid.UUID, file_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> None:
    service = ProjectService(db)
    record = await service.get_file_owned(user, project_id, file_id)
    storage_key = record.storage_key
    await db.delete(record)
    await db.commit()
    delete_stored_file(storage_key)


@router.post(
    "/{project_id}/files/{file_id}/apply-diff",
    response_model=ApplyDiffResult,
    summary="Apply a unified diff to a project file",
)
async def apply_diff(
    project_id: uuid.UUID,
    file_id: uuid.UUID,
    payload: ApplyDiffRequest,
    user: VerifiedUser,
    db: DbSession,
) -> ApplyDiffResult:
    """Apply a patch produced by the assistant.

    The patch must match the stored file exactly; a mismatch is rejected rather
    than guessed at. `dry_run` reports applicability without writing.
    """
    record = await ProjectService(db).get_file_owned(user, project_id, file_id)
    original = read_stored_text(record.storage_key)
    updated = apply_unified_diff(original, payload.diff)

    counts = summarise_diff(payload.diff)
    preview = updated[:2_000]

    if payload.dry_run:
        return ApplyDiffResult(
            applied=False,
            filename=record.filename,
            added_lines=counts["added"],
            removed_lines=counts["removed"],
            new_sha256=None,
            preview=preview,
        )

    digest, size = update_stored_text(record.storage_key, updated)
    record.extracted_text = updated[:200_000]
    record.sha256 = digest
    record.size_bytes = size
    record.truncated = len(updated) > 200_000
    await db.commit()
    await db.refresh(record)

    return ApplyDiffResult(
        applied=True,
        filename=record.filename,
        added_lines=counts["added"],
        removed_lines=counts["removed"],
        new_sha256=digest,
        preview=preview,
    )


@router.get(
    "/{project_id}/context",
    response_model=ContextPreview,
    summary="Preview which files the AI would receive for a query",
)
async def preview_context(
    project_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    q: str = Query(min_length=1, max_length=2_000),
) -> ContextPreview:
    await ProjectService(db).get_owned(user, project_id)
    files = await retrieve_project_context(db, project_id=project_id, query=q)
    return ContextPreview(
        query=q,
        files=files,
        total_chars=sum(len(item["content"]) for item in files),
    )


# --- tasks ----------------------------------------------------------------
@router.get("/{project_id}/tasks", response_model=list[TaskOut], summary="List project tasks")
async def list_tasks(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[TaskOut]:
    tasks = await ProjectService(db).list_tasks(user, project_id)
    return [TaskOut.model_validate(task) for task in tasks]


@router.post(
    "/{project_id}/tasks",
    response_model=TaskOut,
    status_code=status.HTTP_201_CREATED,
    summary="Add a task",
)
async def create_task(
    project_id: uuid.UUID, payload: TaskCreate, user: VerifiedUser, db: DbSession
) -> TaskOut:
    task = await ProjectService(db).create_task(
        user,
        project_id,
        title=payload.title,
        description=payload.description,
        status=payload.status,
        priority=payload.priority,
    )
    return TaskOut.model_validate(task)


@router.patch("/{project_id}/tasks/{task_id}", response_model=TaskOut, summary="Update a task")
async def update_task(
    project_id: uuid.UUID,
    task_id: uuid.UUID,
    payload: TaskUpdate,
    user: CurrentUser,
    db: DbSession,
) -> TaskOut:
    service = ProjectService(db)
    task = await service.get_task_owned(user, project_id, task_id)
    updated = await service.update_task(
        task,
        title=payload.title.strip() if payload.title else None,
        description=payload.description,
        status=payload.status,
        priority=payload.priority,
        position=payload.position,
    )
    return TaskOut.model_validate(updated)


@router.delete(
    "/{project_id}/tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    summary="Delete a task",
)
async def delete_task(
    project_id: uuid.UUID, task_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> None:
    service = ProjectService(db)
    task = await service.get_task_owned(user, project_id, task_id)
    await service.delete_task(task)
