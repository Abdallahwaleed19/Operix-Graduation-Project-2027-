"""
app/api/v1/endpoints/alerts.py
REST API endpoints for tenant-scoped Alerts retrieval, read/unread state,
alert-level acknowledge/resolve lifecycle, and delivery dispatch (/api/v1/alerts/*).
"""
from datetime import datetime
from typing import Dict, Optional
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.orm import Session

from ....core.database import get_db, set_tenant_context
from ....core.security import AuthorizationException
from ....models.enums import AlertStatus, SeverityLevel
from ....schemas.alerts import (
    AlertDetailResponse,
    AlertListResponse,
    AlertMarkAllReadResponse,
    AlertResolveRequest,
    AlertResponse,
    AlertUnreadCountResponse,
)
from ....schemas.common import APIResponse, APIResponseMeta
from ....services.alert_service import AlertService
from ....services.notification_delivery_service import NotificationDeliveryService
from ...deps import AuthenticatedUser, get_current_user_context

router = APIRouter(prefix="/alerts", tags=["Alerts Management"])

_ALERT_OPERATOR_ROLES = frozenset({"safety_supervisor", "factory_manager", "factory_admin", "platform_admin"})


def _require_alert_operator(user: AuthenticatedUser) -> None:
    if (user.role or "").strip().lower() not in _ALERT_OPERATOR_ROLES:
        raise AuthorizationException(
            "Insufficient permissions to update alert lifecycle.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )


def _get_scoped_db(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> Session:
    set_tenant_context(db, factory_id=user.factory_id, user_id=user.user_id)
    return db


@router.get(
    "",
    response_model=APIResponse[AlertListResponse],
    status_code=status.HTTP_200_OK,
    summary="List Factory Alerts",
)
def list_alerts(
    severity: Optional[SeverityLevel] = Query(default=None),
    alert_status: Optional[AlertStatus] = Query(default=None, alias="status"),
    incident_id: Optional[uuid.UUID] = Query(default=None),
    camera_id: Optional[uuid.UUID] = Query(default=None),
    from_date: Optional[datetime] = Query(default=None),
    to_date: Optional[datetime] = Query(default=None),
    is_read: Optional[bool] = Query(default=None),
    lifecycle_state: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[AlertListResponse]:
    items, total = AlertService.list_alerts(
        db=db,
        factory_id=user.factory_id,
        severity=severity,
        status=alert_status,
        incident_id=incident_id,
        camera_id=camera_id,
        from_date=from_date,
        to_date=to_date,
        is_read=is_read,
        lifecycle_state=lifecycle_state,
        limit=limit,
        offset=offset,
    )
    unread_count = AlertService.get_unread_count(db, user.factory_id)
    return APIResponse(
        status="success",
        data=AlertListResponse(
            items=items,
            total=total,
            unread_count=unread_count,
            limit=limit,
            offset=offset,
        ),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/unread-count",
    response_model=APIResponse[AlertUnreadCountResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Unread Alert Count",
)
def get_unread_count(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[AlertUnreadCountResponse]:
    count = AlertService.get_unread_count(db, user.factory_id)
    return APIResponse(
        status="success",
        data=AlertUnreadCountResponse(unread_count=count),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "/mark-all-read",
    response_model=APIResponse[AlertMarkAllReadResponse],
    status_code=status.HTTP_200_OK,
    summary="Mark All Factory Alerts as Read",
)
def mark_all_alerts_read(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[AlertMarkAllReadResponse]:
    updated = AlertService.mark_all_read(
        db=db,
        factory_id=user.factory_id,
        user_id=user.user_id,
        user_role=user.role,
    )
    db.commit()
    return APIResponse(
        status="success",
        data=AlertMarkAllReadResponse(updated_count=updated),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/{alert_id}",
    response_model=APIResponse[AlertDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Alert Details",
)
def get_alert(
    alert_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[AlertDetailResponse]:
    detail = AlertService.get_alert_detail(
        db=db,
        factory_id=user.factory_id,
        alert_id=alert_id,
    )
    return APIResponse(
        status="success",
        data=detail,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.patch(
    "/{alert_id}/read",
    response_model=APIResponse[AlertResponse],
    status_code=status.HTTP_200_OK,
    summary="Mark Alert as Read",
)
def mark_alert_read(
    alert_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[AlertResponse]:
    alert_resp, ws_payload = AlertService.mark_read(
        db=db,
        factory_id=user.factory_id,
        user_id=user.user_id,
        user_role=user.role,
        alert_id=alert_id,
    )
    db.commit()
    background_tasks.add_task(AlertService.broadcast_event, user.factory_id, ws_payload)
    return APIResponse(
        status="success",
        data=alert_resp,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.patch(
    "/{alert_id}/acknowledge",
    response_model=APIResponse[AlertResponse],
    status_code=status.HTTP_200_OK,
    summary="Acknowledge Alert (Alert-Level Lifecycle)",
)
def acknowledge_alert(
    alert_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[AlertResponse]:
    _require_alert_operator(user)
    alert_resp, ws_payload = AlertService.acknowledge_alert(
        db=db,
        factory_id=user.factory_id,
        user_id=user.user_id,
        user_role=user.role,
        alert_id=alert_id,
    )
    db.commit()
    background_tasks.add_task(AlertService.broadcast_event, user.factory_id, ws_payload)
    return APIResponse(
        status="success",
        data=alert_resp,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.patch(
    "/{alert_id}/resolve",
    response_model=APIResponse[AlertResponse],
    status_code=status.HTTP_200_OK,
    summary="Resolve Alert (Alert-Level Lifecycle)",
)
def resolve_alert(
    alert_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    body: Optional[AlertResolveRequest] = None,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[AlertResponse]:
    _require_alert_operator(user)
    note = body.resolution_note if body is not None else None
    alert_resp, ws_payload = AlertService.resolve_alert(
        db=db,
        factory_id=user.factory_id,
        user_id=user.user_id,
        user_role=user.role,
        alert_id=alert_id,
        resolution_note=note,
    )
    db.commit()
    background_tasks.add_task(AlertService.broadcast_event, user.factory_id, ws_payload)
    return APIResponse(
        status="success",
        data=alert_resp,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "/{alert_id}/dispatch",
    response_model=APIResponse[Dict[str, int]],
    status_code=status.HTTP_200_OK,
    summary="Dispatch Pending Alert Deliveries",
)
def dispatch_alert_deliveries(
    alert_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[Dict[str, int]]:
    _require_alert_operator(user)
    AlertService.get_alert_detail(db=db, factory_id=user.factory_id, alert_id=alert_id)
    summary = NotificationDeliveryService.dispatch_pending_for_factory(
        db=db,
        factory_id=user.factory_id,
        alert_id=alert_id,
    )
    db.commit()
    return APIResponse(
        status="success",
        data=summary,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )
