"""Orchestration around the sandbox runner: validation, persistence, metering."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ForbiddenError, SandboxError
from app.models.enums import ExecutionStatus, UsageKind
from app.models.execution import ExecutionRun
from app.models.usage import UsageRecord
from app.models.user import User
from app.services.billing import service as billing
from app.services.sandbox.docker_runner import DockerSandboxRunner, SandboxRunner
from app.services.sandbox.types import LANGUAGE_COMMANDS, SandboxRequest, validate_files

_runner_override: SandboxRunner | None = None


def set_runner(runner: SandboxRunner | None) -> None:
    """Test hook: replace the Docker runner without touching the daemon."""
    global _runner_override
    _runner_override = runner


def get_runner() -> SandboxRunner:
    if _runner_override is not None:
        return _runner_override

    settings = get_settings()
    return DockerSandboxRunner(
        socket_path=settings.SANDBOX_DOCKER_SOCKET,
        image_python=settings.SANDBOX_IMAGE_PYTHON,
        image_bash=settings.SANDBOX_IMAGE_BASH,
        timeout_seconds=settings.SANDBOX_TIMEOUT_SECONDS,
        memory_mb=settings.SANDBOX_MEMORY_MB,
        cpu_limit=settings.SANDBOX_CPU_LIMIT,
        disk_mb=settings.SANDBOX_DISK_MB,
        pids_limit=settings.SANDBOX_PIDS_LIMIT,
        max_output_bytes=settings.SANDBOX_MAX_OUTPUT_BYTES,
    )


def _require_enabled() -> None:
    if not get_settings().SANDBOX_ENABLED:
        raise SandboxError("Code execution is disabled on this deployment.")


async def execute(
    db: AsyncSession,
    *,
    user: User,
    language: str,
    files: dict[str, str],
    command: list[str] | None = None,
    stdin: str | None = None,
    project_id: uuid.UUID | None = None,
) -> ExecutionRun:
    _require_enabled()
    settings = get_settings()
    await billing.enforce_quota(db, user, "execution")

    if language not in LANGUAGE_COMMANDS:
        raise SandboxError(f"Language {language!r} is not supported.")

    files = validate_files(
        files,
        max_files=settings.SANDBOX_MAX_FILES,
        max_file_bytes=settings.SANDBOX_MAX_FILE_BYTES,
        max_payload_bytes=settings.SANDBOX_MAX_PAYLOAD_BYTES,
    )

    if command is not None:
        if not command or len(command) > 32:
            raise SandboxError("Invalid command.")
        if any(not isinstance(part, str) or len(part) > 256 for part in command):
            raise SandboxError("Invalid command.")

    if stdin is not None:
        if len(stdin.encode("utf-8")) > settings.SANDBOX_MAX_FILE_BYTES:
            raise SandboxError("Standard input is too large.")
        files = {**files, ".stdin": stdin}

    run = ExecutionRun(
        user_id=user.id,
        project_id=project_id,
        language=language,
        status=ExecutionStatus.RUNNING,
        source_code="\n\n".join(f"# {path}\n{body}" for path, body in files.items())[:20_000],
    )
    db.add(run)
    await db.commit()
    await db.refresh(run)

    try:
        result = await get_runner().run(
            SandboxRequest(language=language, files=files, command=command)
        )
    except SandboxError:
        run.status = ExecutionStatus.ERROR
        run.stderr = "The execution sandbox is unavailable."
        await db.commit()
        raise

    run.status = ExecutionStatus(result.status)
    run.exit_code = result.exit_code
    run.stdout = result.stdout
    run.stderr = result.stderr
    run.duration_ms = result.duration_ms
    run.output_truncated = result.truncated

    db.add(
        UsageRecord(
            user_id=user.id,
            kind=UsageKind.EXECUTION,
            provider="sandbox",
            model=language,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
        )
    )
    await db.commit()
    await db.refresh(run)
    return run


async def list_runs(db: AsyncSession, *, user: User, limit: int = 50) -> list[ExecutionRun]:
    result = await db.execute(
        select(ExecutionRun)
        .where(ExecutionRun.user_id == user.id)
        .order_by(ExecutionRun.created_at.desc())
        .limit(limit)
    )
    return list(result.scalars())


async def get_run(db: AsyncSession, *, user: User, run_id: uuid.UUID) -> ExecutionRun:
    run = await db.get(ExecutionRun, run_id)
    if run is None or run.user_id != user.id:
        # Same rule as the rest of the API: never confirm an id exists.
        from app.core.errors import NotFoundError

        raise NotFoundError("Execution not found.")
    return run


async def delete_run(db: AsyncSession, *, user: User, run_id: uuid.UUID) -> None:
    run = await get_run(db, user=user, run_id=run_id)
    await db.delete(run)
    await db.commit()


def ensure_owner(run: ExecutionRun, user: User) -> None:
    if run.user_id != user.id:
        raise ForbiddenError()
