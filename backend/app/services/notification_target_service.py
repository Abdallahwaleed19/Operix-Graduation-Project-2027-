"""
app/services/notification_target_service.py
Tenant-scoped CRUD service for Factory Notification Targets (`notification_targets`).
"""
from __future__ import annotations

from typing import List, Optional, Tuple
import uuid

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..core.errors import ResourceNotFoundException
from ..models.incidents import NotificationTarget
from ..schemas.admin import NotificationTargetCreate, NotificationTargetUpdate
from .audit_service import AuditService


class NotificationTargetService:
    """Caller owns DB session commit/rollback and RLS tenant context."""

    @staticmethod
    def list_targets(
        db: Session,
        factory_id: uuid.UUID,
    ) -> Tuple[List[NotificationTarget], int]:
        total = int(
            db.execute(
                select(func.count())
                .select_from(NotificationTarget)
                .where(NotificationTarget.factory_id == factory_id)
            ).scalar_one()
        )
        rows = (
            db.execute(
                select(NotificationTarget)
                .where(NotificationTarget.factory_id == factory_id)
                .order_by(desc(NotificationTarget.created_at), desc(NotificationTarget.id))
            )
            .scalars()
            .all()
        )
        return list(rows), total

    @staticmethod
    def get_target(
        db: Session,
        factory_id: uuid.UUID,
        target_id: uuid.UUID,
    ) -> NotificationTarget:
        target = db.execute(
            select(NotificationTarget).where(
                NotificationTarget.factory_id == factory_id,
                NotificationTarget.id == target_id,
            )
        ).scalar_one_or_none()
        if target is None:
            raise ResourceNotFoundException("NotificationTarget", target_id)
        return target

    @staticmethod
    def create_target(
        db: Session,
        *,
        factory_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        actor_role: str,
        target_in: NotificationTargetCreate,
    ) -> NotificationTarget:
        target = NotificationTarget(
            factory_id=factory_id,
            label=target_in.label.strip(),
            channel=target_in.channel,
            address=target_in.address.strip(),
            min_severity=target_in.min_severity,
            is_enabled=target_in.is_enabled,
        )
        db.add(target)
        db.flush()
        AuditService.record(
            db,
            factory_id=factory_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action="notification_target.create",
            resource_type="notification_target",
            resource_id=target.id,
            details={"label": target.label, "channel": target.channel.value, "min_severity": target.min_severity.value},
        )
        db.refresh(target)
        return target

    @staticmethod
    def update_target(
        db: Session,
        *,
        factory_id: uuid.UUID,
        target_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        actor_role: str,
        target_in: NotificationTargetUpdate,
    ) -> NotificationTarget:
        target = NotificationTargetService.get_target(db, factory_id, target_id)
        updates = target_in.model_dump(exclude_unset=True)
        for field, value in updates.items():
            if field in ("label", "address") and isinstance(value, str):
                value = value.strip()
            setattr(target, field, value)
        db.flush()
        AuditService.record(
            db,
            factory_id=factory_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action="notification_target.update",
            resource_type="notification_target",
            resource_id=target.id,
            details={"updated_fields": sorted(updates.keys()), "is_enabled": target.is_enabled},
        )
        db.refresh(target)
        return target

    @staticmethod
    def delete_target(
        db: Session,
        *,
        factory_id: uuid.UUID,
        target_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        actor_role: str,
    ) -> None:
        target = NotificationTargetService.get_target(db, factory_id, target_id)
        label = target.label
        channel = target.channel.value
        db.delete(target)
        db.flush()
        AuditService.record(
            db,
            factory_id=factory_id,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action="notification_target.delete",
            resource_type="notification_target",
            resource_id=target_id,
            details={"label": label, "channel": channel},
        )
