"""Workspace & AuditLog data access."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from study_map_studio.models.learning import AuditLog
from study_map_studio.models.workspace import Workspace


class WorkspaceRepository:
    def get_by_id(self, session: Session, workspace_id: str) -> Workspace | None:
        return session.get(Workspace, workspace_id)

    def get_default(self, session: Session) -> Workspace | None:
        stmt = select(Workspace).where(Workspace.is_default.is_(True)).limit(1)
        ws = session.scalar(stmt)
        if ws is not None:
            return ws
        return session.scalar(select(Workspace).order_by(Workspace.created_at).limit(1))

    def list_all(self, session: Session) -> list[Workspace]:
        return list(session.scalars(select(Workspace).order_by(Workspace.created_at)))

    def create(
        self,
        session: Session,
        name: str,
        description: str = "",
        is_default: bool = False,
    ) -> Workspace:
        ws = Workspace(name=name, description=description, is_default=is_default)
        session.add(ws)
        session.flush()
        return ws

    def add_audit_log(
        self,
        session: Session,
        action: str,
        entity_type: str,
        entity_id: str = "",
        detail: str = "",
    ) -> AuditLog:
        entry = AuditLog(
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            detail=detail,
        )
        session.add(entry)
        session.flush()
        return entry
