"""
app/services/alert_service.py
Tenant-scoped service for persisted Alerts, read/unread state, alert-level
acknowledge/resolve lifecycle, linked Incidents/Events, and AlertDeliveries.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import uuid

from sqlalchemy import desc, exists, func, select, update
from sqlalchemy.orm import Session

from ..core.errors import OperixException, ResourceNotFoundException
from ..core.websocket import ws_manager
from ..models.enums import AlertStatus, SeverityLevel
from ..models.incidents import Alert, AlertDelivery, Event, Incident
from ..schemas.alerts import (
    AlertDeliveryResponse,
    AlertDetailResponse,
    AlertEventSummary,
    AlertResponse,
)
from ..schemas.incidents import IncidentResponse
from .audit_service import AuditService


def _compute_lifecycle_state(alert: Alert) -> str:
    if alert.resolved_at is not None:
        return "resolved"
    if alert.acknowledged_at is not None:
        return "acknowledged"
    return "open"


class AlertService:
    """Tenant-scoped alert service; caller owns RLS context and session lifecycle."""

    @staticmethod
    async def broadcast_event(factory_id: uuid.UUID, payload: Dict[str, Any]) -> None:
        await ws_manager.broadcast_to_factory(factory_id, payload)

    @staticmethod
    def _build_alert_response(
        alert: Alert,
        *,
        deliveries_count: int,
        event_id: Optional[uuid.UUID],
        camera_id: Optional[uuid.UUID],
    ) -> AlertResponse:
        return AlertResponse(
            id=alert.id,
            factory_id=alert.factory_id,
            incident_id=alert.incident_id,
            severity=alert.severity,
            message=alert.message,
            status=alert.status,
            created_at=alert.created_at,
            dispatched_at=alert.dispatched_at,
            deliveries_count=deliveries_count,
            event_id=event_id,
            camera_id=camera_id,
            is_read=alert.read_at is not None,
            read_at=alert.read_at,
            read_by=alert.read_by,
            lifecycle_state=_compute_lifecycle_state(alert),
            acknowledged_at=alert.acknowledged_at,
            acknowledged_by=alert.acknowledged_by,
            resolved_at=alert.resolved_at,
            resolved_by=alert.resolved_by,
            resolution_note=alert.resolution_note,
        )

    @staticmethod
    def _enrich_alert_row(db: Session, factory_id: uuid.UUID, alert: Alert) -> AlertResponse:
        deliveries_count = int(
            db.execute(
                select(func.count())
                .select_from(AlertDelivery)
                .where(
                    AlertDelivery.factory_id == factory_id,
                    AlertDelivery.alert_id == alert.id,
                )
            ).scalar_one()
        )
        latest_ev = db.execute(
            select(Event.id, Event.camera_id)
            .where(
                Event.factory_id == factory_id,
                Event.incident_id == alert.incident_id,
            )
            .order_by(desc(Event.detected_at))
            .limit(1)
        ).first()
        return AlertService._build_alert_response(
            alert,
            deliveries_count=deliveries_count,
            event_id=latest_ev.id if latest_ev else None,
            camera_id=latest_ev.camera_id if latest_ev else None,
        )

    @staticmethod
    def _enrich_alert_rows_batch(
        db: Session,
        factory_id: uuid.UUID,
        alerts: List[Alert],
    ) -> List[AlertResponse]:
        """Batch-enrich alerts in two set queries instead of 2N per-row queries."""
        if not alerts:
            return []

        alert_ids = [a.id for a in alerts]
        incident_ids = list({a.incident_id for a in alerts if a.incident_id is not None})

        delivery_counts: dict[uuid.UUID, int] = {}
        count_rows = db.execute(
            select(AlertDelivery.alert_id, func.count())
            .where(
                AlertDelivery.factory_id == factory_id,
                AlertDelivery.alert_id.in_(alert_ids),
            )
            .group_by(AlertDelivery.alert_id)
        ).all()
        for aid, cnt in count_rows:
            delivery_counts[aid] = int(cnt)

        latest_event_by_incident: dict[uuid.UUID, tuple[uuid.UUID, Optional[uuid.UUID]]] = {}
        if incident_ids:
            ev_rows = db.execute(
                select(Event.incident_id, Event.id, Event.camera_id)
                .where(
                    Event.factory_id == factory_id,
                    Event.incident_id.in_(incident_ids),
                )
                .order_by(Event.incident_id, desc(Event.detected_at))
            ).all()
            for inc_id, ev_id, cam_id in ev_rows:
                if inc_id not in latest_event_by_incident:
                    latest_event_by_incident[inc_id] = (ev_id, cam_id)

        results: List[AlertResponse] = []
        for alert in alerts:
            latest_ev = latest_event_by_incident.get(alert.incident_id)
            results.append(
                AlertService._build_alert_response(
                    alert,
                    deliveries_count=delivery_counts.get(alert.id, 0),
                    event_id=latest_ev[0] if latest_ev else None,
                    camera_id=latest_ev[1] if latest_ev else None,
                )
            )
        return results

    @staticmethod
    def get_unread_count(db: Session, factory_id: uuid.UUID) -> int:
        return int(
            db.execute(
                select(func.count())
                .select_from(Alert)
                .where(Alert.factory_id == factory_id, Alert.read_at.is_(None))
            ).scalar_one()
        )

    @staticmethod
    def list_alerts(
        db: Session,
        factory_id: uuid.UUID,
        severity: Optional[SeverityLevel] = None,
        status: Optional[AlertStatus] = None,
        incident_id: Optional[uuid.UUID] = None,
        camera_id: Optional[uuid.UUID] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        is_read: Optional[bool] = None,
        lifecycle_state: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> Tuple[List[AlertResponse], int]:
        filters = [Alert.factory_id == factory_id]
        if severity is not None:
            filters.append(Alert.severity == severity)
        if status is not None:
            filters.append(Alert.status == status)
        if incident_id is not None:
            filters.append(Alert.incident_id == incident_id)
        if from_date is not None:
            filters.append(Alert.created_at >= from_date)
        if to_date is not None:
            filters.append(Alert.created_at <= to_date)
        if is_read is True:
            filters.append(Alert.read_at.is_not(None))
        elif is_read is False:
            filters.append(Alert.read_at.is_(None))
        if lifecycle_state:
            norm = lifecycle_state.strip().lower()
            if norm == "resolved":
                filters.append(Alert.resolved_at.is_not(None))
            elif norm == "acknowledged":
                filters.append(Alert.acknowledged_at.is_not(None))
                filters.append(Alert.resolved_at.is_(None))
            elif norm == "open":
                filters.append(Alert.acknowledged_at.is_(None))
                filters.append(Alert.resolved_at.is_(None))
        if camera_id is not None:
            filters.append(
                exists(
                    select(Event.id).where(
                        Event.factory_id == factory_id,
                        Event.incident_id == Alert.incident_id,
                        Event.camera_id == camera_id,
                    )
                )
            )

        total = int(
            db.execute(select(func.count()).select_from(Alert).where(*filters)).scalar_one()
        )
        rows = (
            db.execute(
                select(Alert)
                .where(*filters)
                .order_by(desc(Alert.created_at), desc(Alert.id))
                .limit(limit)
                .offset(offset)
            )
            .scalars()
            .all()
        )
        items = AlertService._enrich_alert_rows_batch(db, factory_id, list(rows))
        return items, total

    @staticmethod
    def get_alert_detail(
        db: Session,
        factory_id: uuid.UUID,
        alert_id: uuid.UUID,
    ) -> AlertDetailResponse:
        alert = db.execute(
            select(Alert).where(
                Alert.factory_id == factory_id,
                Alert.id == alert_id,
            )
        ).scalar_one_or_none()
        if alert is None:
            raise ResourceNotFoundException("Alert", alert_id)

        base = AlertService._enrich_alert_row(db, factory_id, alert)

        incident = db.execute(
            select(Incident).where(
                Incident.factory_id == factory_id,
                Incident.id == alert.incident_id,
            )
        ).scalar_one_or_none()

        events = (
            db.execute(
                select(Event)
                .where(
                    Event.factory_id == factory_id,
                    Event.incident_id == alert.incident_id,
                )
                .order_by(desc(Event.detected_at))
                .limit(20)
            )
            .scalars()
            .all()
        )

        deliveries = (
            db.execute(
                select(AlertDelivery)
                .where(
                    AlertDelivery.factory_id == factory_id,
                    AlertDelivery.alert_id == alert.id,
                )
                .order_by(desc(AlertDelivery.created_at))
            )
            .scalars()
            .all()
        )

        return AlertDetailResponse(
            **base.model_dump(),
            incident=IncidentResponse.model_validate(incident) if incident else None,
            events=[AlertEventSummary.model_validate(e) for e in events],
            deliveries=[AlertDeliveryResponse.model_validate(d) for d in deliveries],
        )

    @staticmethod
    def _get_alert_or_404(db: Session, factory_id: uuid.UUID, alert_id: uuid.UUID) -> Alert:
        alert = db.execute(
            select(Alert).where(
                Alert.factory_id == factory_id,
                Alert.id == alert_id,
            )
        ).scalar_one_or_none()
        if alert is None:
            raise ResourceNotFoundException("Alert", alert_id)
        return alert

    @staticmethod
    def _ws_alert_updated(alert: Alert, action: str) -> Dict[str, Any]:
        return {
            "type": "alert_updated",
            "factory_id": str(alert.factory_id),
            "data": {
                "alert_id": str(alert.id),
                "incident_id": str(alert.incident_id),
                "action": action,
                "status": alert.status.value,
                "is_read": alert.read_at is not None,
                "read_at": alert.read_at.isoformat() if alert.read_at else None,
                "lifecycle_state": _compute_lifecycle_state(alert),
                "acknowledged_at": alert.acknowledged_at.isoformat() if alert.acknowledged_at else None,
                "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
                "resolution_note": alert.resolution_note,
            },
            "sent_at": datetime.now(timezone.utc).isoformat(),
        }

    @staticmethod
    def mark_read(
        db: Session,
        *,
        factory_id: uuid.UUID,
        user_id: uuid.UUID,
        user_role: str,
        alert_id: uuid.UUID,
    ) -> Tuple[AlertResponse, Dict[str, Any]]:
        alert = AlertService._get_alert_or_404(db, factory_id, alert_id)
        if alert.read_at is None:
            alert.read_at = datetime.now(timezone.utc)
            alert.read_by = user_id
            db.flush()
            AuditService.record(
                db,
                factory_id=factory_id,
                actor_user_id=user_id,
                actor_role=user_role,
                action="alert.mark_read",
                resource_type="alert",
                resource_id=alert.id,
            )
        return AlertService._enrich_alert_row(db, factory_id, alert), AlertService._ws_alert_updated(alert, "read")

    @staticmethod
    def mark_all_read(
        db: Session,
        *,
        factory_id: uuid.UUID,
        user_id: uuid.UUID,
        user_role: str,
    ) -> int:
        now = datetime.now(timezone.utc)
        res = db.execute(
            update(Alert)
            .where(Alert.factory_id == factory_id, Alert.read_at.is_(None))
            .values(read_at=now, read_by=user_id)
        )
        updated = int(res.rowcount or 0)
        if updated > 0:
            AuditService.record(
                db,
                factory_id=factory_id,
                actor_user_id=user_id,
                actor_role=user_role,
                action="alert.mark_all_read",
                resource_type="alert",
                details={"updated_count": updated},
            )
        db.flush()
        return updated

    @staticmethod
    def acknowledge_alert(
        db: Session,
        *,
        factory_id: uuid.UUID,
        user_id: uuid.UUID,
        user_role: str,
        alert_id: uuid.UUID,
    ) -> Tuple[AlertResponse, Dict[str, Any]]:
        alert = AlertService._get_alert_or_404(db, factory_id, alert_id)
        if alert.resolved_at is not None:
            raise OperixException(
                message="Cannot acknowledge an alert that is already resolved.",
                status_code=400,
                error_code="INVALID_STATE_TRANSITION",
            )
        now = datetime.now(timezone.utc)
        if alert.acknowledged_at is None:
            alert.acknowledged_at = now
            alert.acknowledged_by = user_id
        if alert.read_at is None:
            alert.read_at = now
            alert.read_by = user_id
        db.flush()
        AuditService.record(
            db,
            factory_id=factory_id,
            actor_user_id=user_id,
            actor_role=user_role,
            action="alert.acknowledge",
            resource_type="alert",
            resource_id=alert.id,
            details={"incident_id": str(alert.incident_id)},
        )
        return AlertService._enrich_alert_row(db, factory_id, alert), AlertService._ws_alert_updated(alert, "acknowledged")

    @staticmethod
    def resolve_alert(
        db: Session,
        *,
        factory_id: uuid.UUID,
        user_id: uuid.UUID,
        user_role: str,
        alert_id: uuid.UUID,
        resolution_note: Optional[str] = None,
    ) -> Tuple[AlertResponse, Dict[str, Any]]:
        alert = AlertService._get_alert_or_404(db, factory_id, alert_id)
        if alert.resolved_at is not None:
            raise OperixException(
                message="Alert is already resolved.",
                status_code=400,
                error_code="INVALID_STATE_TRANSITION",
            )
        now = datetime.now(timezone.utc)
        alert.resolved_at = now
        alert.resolved_by = user_id
        if resolution_note is not None:
            alert.resolution_note = resolution_note
        if alert.read_at is None:
            alert.read_at = now
            alert.read_by = user_id
        db.flush()
        AuditService.record(
            db,
            factory_id=factory_id,
            actor_user_id=user_id,
            actor_role=user_role,
            action="alert.resolve",
            resource_type="alert",
            resource_id=alert.id,
            details={"incident_id": str(alert.incident_id), "has_note": bool(resolution_note)},
        )
        return AlertService._enrich_alert_row(db, factory_id, alert), AlertService._ws_alert_updated(alert, "resolved")
