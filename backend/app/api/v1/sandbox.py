"""Sandboxed code execution."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request, status

from app.api.deps import DbSession, VerifiedUser, rate_limit
from app.core.config import get_settings
from app.schemas.execution import ExecutionOut, ExecutionRequest
from app.services.sandbox import service as sandbox

router = APIRouter(prefix="/sandbox", tags=["sandbox"])


@router.post(
    "/run",
    response_model=ExecutionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Run code in an isolated container",
)
async def run_code(
    payload: ExecutionRequest, request: Request, user: VerifiedUser, db: DbSession
) -> ExecutionOut:
    await rate_limit(request, scope="sandbox", limit=get_settings().SANDBOX_RUNS_PER_MINUTE)
    run = await sandbox.execute(
        db,
        user=user,
        language=payload.language,
        files=payload.files,
        command=payload.command,
        stdin=payload.stdin,
        project_id=payload.project_id,
    )
    return ExecutionOut.model_validate(run)


@router.get("/runs", response_model=list[ExecutionOut], summary="List your executions")
async def list_runs(
    user: VerifiedUser, db: DbSession, limit: int = Query(default=50, ge=1, le=200)
) -> list[ExecutionOut]:
    runs = await sandbox.list_runs(db, user=user, limit=limit)
    return [ExecutionOut.model_validate(run) for run in runs]


@router.get("/runs/{run_id}", response_model=ExecutionOut, summary="Fetch one execution")
async def get_run(run_id: uuid.UUID, user: VerifiedUser, db: DbSession) -> ExecutionOut:
    run = await sandbox.get_run(db, user=user, run_id=run_id)
    return ExecutionOut.model_validate(run)


@router.delete("/runs/{run_id}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def delete_run(run_id: uuid.UUID, user: VerifiedUser, db: DbSession) -> None:
    await sandbox.delete_run(db, user=user, run_id=run_id)
