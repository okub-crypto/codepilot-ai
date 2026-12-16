"""Project persistence and ownership scoping."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.core.errors import NotFoundError as _NotFoundError
from app.models.project import Project, ProjectFile, Task
from app.models.user import User


class ProjectService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_owned(self, user: User, project_id: uuid.UUID) -> Project:
        project = await self.db.get(Project, project_id)
        if project is None or project.owner_id != user.id:
            raise NotFoundError("Project not found.")
        return project

    async def list_for_user(
        self,
        user: User,
        *,
        search: str | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Project]:
        stmt = select(Project).where(Project.owner_id == user.id)
        if search:
            stmt = stmt.where(Project.name.ilike(f"%{search.strip()}%"))
        if status:
            stmt = stmt.where(Project.status == status)
        stmt = (
            stmt.order_by(Project.updated_at.desc())
            .limit(min(limit, 100))
            .offset(offset)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def create(
        self,
        user: User,
        *,
        name: str,
        description: str = "",
        language: str = "",
        repository_url: str | None = None,
    ) -> Project:
        project = Project(
            owner_id=user.id,
            name=name.strip(),
            description=description.strip(),
            language=language.strip(),
            repository_url=repository_url,
        )
        self.db.add(project)
        await self.db.commit()
        await self.db.refresh(project)
        return project

    async def update(self, project: Project, **fields) -> Project:
        for key, value in fields.items():
            if value is not None:
                setattr(project, key, value)
        await self.db.commit()
        await self.db.refresh(project)
        return project

    async def delete(self, project: Project) -> list[str]:
        """Delete a project, returning storage keys the caller must unlink."""
        stmt = select(ProjectFile.storage_key).where(ProjectFile.project_id == project.id)
        keys = list((await self.db.execute(stmt)).scalars().all())
        await self.db.delete(project)
        await self.db.commit()
        return keys

    async def file_counts(self, user: User, project_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        if not project_ids:
            return {}
        stmt = (
            select(ProjectFile.project_id, func.count(ProjectFile.id))
            .where(ProjectFile.project_id.in_(project_ids))
            .group_by(ProjectFile.project_id)
        )
        return {row[0]: int(row[1]) for row in (await self.db.execute(stmt)).all()}

    async def task_counts(self, user: User, project_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        if not project_ids:
            return {}
        stmt = (
            select(Task.project_id, func.count(Task.id))
            .where(Task.project_id.in_(project_ids))
            .group_by(Task.project_id)
        )
        return {row[0]: int(row[1]) for row in (await self.db.execute(stmt)).all()}

    # --- files -----------------------------------------------------------
    async def get_file_owned(
        self, user: User, project_id: uuid.UUID, file_id: uuid.UUID
    ) -> ProjectFile:
        await self.get_owned(user, project_id)
        record = await self.db.get(ProjectFile, file_id)
        if record is None or record.project_id != project_id:
            raise NotFoundError("File not found.")
        return record

    async def list_files(self, user: User, project_id: uuid.UUID) -> list[ProjectFile]:
        await self.get_owned(user, project_id)
        stmt = (
            select(ProjectFile)
            .where(ProjectFile.project_id == project_id)
            .order_by(ProjectFile.created_at.desc())
        )
        return list((await self.db.execute(stmt)).scalars().all())

    # --- tasks -----------------------------------------------------------
    async def list_tasks(self, user: User, project_id: uuid.UUID) -> list[Task]:
        await self.get_owned(user, project_id)
        stmt = (
            select(Task)
            .where(Task.project_id == project_id)
            .order_by(Task.status, Task.position, Task.created_at)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    async def get_task_owned(
        self, user: User, project_id: uuid.UUID, task_id: uuid.UUID
    ) -> Task:
        await self.get_owned(user, project_id)
        task = await self.db.get(Task, task_id)
        if task is None or task.project_id != project_id:
            raise _NotFoundError("Task not found.")
        return task

    async def create_task(
        self,
        user: User,
        project_id: uuid.UUID,
        *,
        title: str,
        description: str = "",
        status: str | None = None,
        priority: str | None = None,
    ) -> Task:
        await self.get_owned(user, project_id)
        existing = await self.list_tasks(user, project_id)
        task = Task(
            project_id=project_id,
            title=title.strip(),
            description=description.strip(),
            position=len(existing),
            **({"status": status} if status else {}),
            **({"priority": priority} if priority else {}),
        )
        self.db.add(task)
        await self.db.commit()
        await self.db.refresh(task)
        return task

    async def update_task(self, task: Task, **fields) -> Task:
        for key, value in fields.items():
            if value is not None:
                setattr(task, key, value)
        await self.db.commit()
        await self.db.refresh(task)
        return task

    async def delete_task(self, task: Task) -> None:
        await self.db.delete(task)
        await self.db.commit()
