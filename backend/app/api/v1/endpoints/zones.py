"""
app/api/v1/endpoints/zones.py
REST API endpoints for tenant-safe persistent Monitoring Zones CRUD (/api/v1/zones).
"""
from __future__ import annotations

from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ....core.database import get_db, set_tenant_context
from ....core.security import AuthorizationException
from ....models.enums import ZoneType
from ....schemas.common import APIResponse, APIResponseMeta
from ....schemas.zones import (
    MonitoringZoneCreate,
    MonitoringZoneListResponse,
    MonitoringZoneResponse,
    MonitoringZoneUpdate,
)
from ....services.zone_service import ZoneService
from ...deps import AuthenticatedUser, get_current_user_context

router = APIRouter(prefix="/zones", tags=["Monitoring Zones"])

_ZONE_WRITE_ROLES = frozenset({"safety_supervisor", "factory_manager", "factory_admin", "platform_admin"})


def _require_zone_writer(user: AuthenticatedUser) -> None:
    if (user.role or "").strip().lower() not in _ZONE_WRITE_ROLES:
        raise AuthorizationException(
            "Insufficient permissions to manage monitoring zones.",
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
    response_model=APIResponse[MonitoringZoneListResponse],
    status_code=status.HTTP_200_OK,
    summary="List Monitoring Zones",
)
def list_zones(
    camera_id: Optional[uuid.UUID] = Query(default=None, description="Filter by camera UUID"),
    zone_type: Optional[ZoneType] = Query(default=None, description="Filter by zone type"),
    is_active: Optional[bool] = Query(default=None, description="Filter by active flag"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[MonitoringZoneListResponse]:
    items, total = ZoneService.list_zones(
        db=db,
        factory_id=user.factory_id,
        camera_id=camera_id,
        zone_type=zone_type,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    return APIResponse(
        status="success",
        data=MonitoringZoneListResponse(items=items, total=total),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/{zone_id}",
    response_model=APIResponse[MonitoringZoneResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Monitoring Zone by ID",
)
def get_zone(
    zone_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[MonitoringZoneResponse]:
    zone = ZoneService.get_zone(db=db, factory_id=user.factory_id, zone_id=zone_id)
    return APIResponse(
        status="success",
        data=zone,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "",
    response_model=APIResponse[MonitoringZoneResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Monitoring Zone",
)
def create_zone(
    zone_in: MonitoringZoneCreate,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[MonitoringZoneResponse]:
    _require_zone_writer(user)
    zone = ZoneService.create_zone(
        db=db,
        factory_id=user.factory_id,
        zone_in=zone_in,
        actor_user_id=user.user_id,
        actor_role=user.role,
    )
    return APIResponse(
        status="success",
        data=zone,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.patch(
    "/{zone_id}",
    response_model=APIResponse[MonitoringZoneResponse],
    status_code=status.HTTP_200_OK,
    summary="Update Monitoring Zone",
)
@router.put(
    "/{zone_id}",
    response_model=APIResponse[MonitoringZoneResponse],
    status_code=status.HTTP_200_OK,
    summary="Replace/Update Monitoring Zone",
)
def update_zone(
    zone_id: uuid.UUID,
    zone_in: MonitoringZoneUpdate,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[MonitoringZoneResponse]:
    _require_zone_writer(user)
    zone = ZoneService.update_zone(
        db=db,
        factory_id=user.factory_id,
        zone_id=zone_id,
        zone_in=zone_in,
        actor_user_id=user.user_id,
        actor_role=user.role,
    )
    return APIResponse(
        status="success",
        data=zone,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.delete(
    "/{zone_id}",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Delete Monitoring Zone",
)
def delete_zone(
    zone_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[dict]:
    _require_zone_writer(user)
    res = ZoneService.delete_zone(
        db=db,
        factory_id=user.factory_id,
        zone_id=zone_id,
        actor_user_id=user.user_id,
        actor_role=user.role,
    )
    return APIResponse(
        status="success",
        data=res,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )
