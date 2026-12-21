"""
app/services/audit_service.py
Tenant-scoped security and operational audit logging service (`audit_logs`).
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..models.audit import AuditLog


class AuditService:
    """Caller owns DB session commit/rollback and RLS tenant context."""

    @staticmethod
    def record(
        db: Session,
        *,
        factory_id: uuid.UUID,
        action: str,
        resource_type: str,
        resource_id: Optional[str | uuid.UUID] = None,
        actor_user_id: Optional[uuid.UUID] = None,
        actor_role: Optional[str] = None,
        outcome: str = "success",
        details: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
    ) -> AuditLog:
        entry = AuditLog(
            factory_id=factory_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=action[:80],
            resource_type=resource_type[:60],
            resource_id=str(resource_id)[:120] if resource_id is not None else None,
            outcome=outcome[:20],
            details=details,
            ip_address=ip_address[:64] if ip_address else None,
            created_at=datetime.now(timezone.utc),
        )
        db.add(entry)
        db.flush()
        return entry

    @staticmethod
    def list_logs(
        db: Session,
        *,
        factory_id: uuid.UUID,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        actor_user_id: Optional[uuid.UUID] = None,
        outcome: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[AuditLog], int]:
        filters = [AuditLog.factory_id == factory_id]
        if action:
            filters.append(AuditLog.action == action.strip())
        if resource_type:
            filters.append(AuditLog.resource_type == resource_type.strip())
        if actor_user_id is not None:
            filters.append(AuditLog.actor_user_id == actor_user_id)
        if outcome:
            filters.append(AuditLog.outcome == outcome.strip())

        total = int(
            db.execute(select(func.count()).select_from(AuditLog).where(*filters)).scalar_one()
        )
        items = (
            db.execute(
                select(AuditLog)
                .where(*filters)
                .order_by(desc(AuditLog.created_at), desc(AuditLog.id))
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        return list(items), total
