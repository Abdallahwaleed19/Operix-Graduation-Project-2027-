"""
app/api/v1/endpoints/factories.py
REST API endpoints for tenant-scoped Factory Settings.
"""
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ....core.database import get_db, set_tenant_context
from ....core.security import AuthorizationException
from ....schemas.admin import (
    FactorySettingsResponse,
    FactorySettingsUpdate,
    NotificationTargetCreate,
    NotificationTargetListResponse,
    NotificationTargetResponse,
    NotificationTargetUpdate,
)
from ....schemas.common import APIResponse, APIResponseMeta
from ....services.admin_service import AdminService
from ....services.notification_target_service import NotificationTargetService
from ...deps import AuthenticatedUser, get_current_user_context

router = APIRouter(prefix="/factories", tags=["Factory Settings"])

_FACTORY_ADMIN_ROLES = frozenset({"factory_manager", "factory_admin", "platform_admin"})


def _get_scoped_db(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> Session:
    set_tenant_context(db, factory_id=user.factory_id, user_id=user.user_id)
    return db


@router.get(
    "/current",
    response_model=APIResponse[FactorySettingsResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Current Factory Settings",
)
def get_current_factory(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[FactorySettingsResponse]:
    factory = AdminService.get_factory(db, user.factory_id)
    return APIResponse(
        status="success",
        data=FactorySettingsResponse.model_validate(factory),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.patch(
    "/current",
    response_model=APIResponse[FactorySettingsResponse],
    status_code=status.HTTP_200_OK,
    summary="Update Current Factory Settings",
)
def update_current_factory(
    update_in: FactorySettingsUpdate,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[FactorySettingsResponse]:
    if user.role.strip().lower() not in _FACTORY_ADMIN_ROLES:
        raise AuthorizationException(
            "Insufficient permissions to update factory settings.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )
    factory = AdminService.update_factory(db, user.factory_id, update_in)
    return APIResponse(
        status="success",
        data=FactorySettingsResponse.model_validate(factory),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/current/notification-targets",
    response_model=APIResponse[NotificationTargetListResponse],
    status_code=status.HTTP_200_OK,
    summary="List Factory Notification Targets",
)
def list_notification_targets(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[NotificationTargetListResponse]:
    items, total = NotificationTargetService.list_targets(db, user.factory_id)
    return APIResponse(
        status="success",
        data=NotificationTargetListResponse(
            items=[NotificationTargetResponse.model_validate(i) for i in items],
            total=total,
        ),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "/current/notification-targets",
    response_model=APIResponse[NotificationTargetResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create Factory Notification Target",
)
def create_notification_target(
    target_in: NotificationTargetCreate,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[NotificationTargetResponse]:
    if user.role.strip().lower() not in _FACTORY_ADMIN_ROLES:
        raise AuthorizationException(
            "Insufficient permissions to create notification targets.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )
    target = NotificationTargetService.create_target(
        db,
        factory_id=user.factory_id,
        actor_user_id=user.user_id,
        actor_role=user.role,
        target_in=target_in,
    )
    target_resp = NotificationTargetResponse.model_validate(target)
    db.commit()
    return APIResponse(
        status="success",
        data=target_resp,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.patch(
    "/current/notification-targets/{target_id}",
    response_model=APIResponse[NotificationTargetResponse],
    status_code=status.HTTP_200_OK,
    summary="Update Factory Notification Target",
)
def update_notification_target(
    target_id: uuid.UUID,
    target_in: NotificationTargetUpdate,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[NotificationTargetResponse]:
    if user.role.strip().lower() not in _FACTORY_ADMIN_ROLES:
        raise AuthorizationException(
            "Insufficient permissions to update notification targets.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )
    target = NotificationTargetService.update_target(
        db,
        factory_id=user.factory_id,
        target_id=target_id,
        actor_user_id=user.user_id,
        actor_role=user.role,
        target_in=target_in,
    )
    target_resp = NotificationTargetResponse.model_validate(target)
    db.commit()
    return APIResponse(
        status="success",
        data=target_resp,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.delete(
    "/current/notification-targets/{target_id}",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Delete Factory Notification Target",
)
def delete_notification_target(
    target_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[dict]:
    if user.role.strip().lower() not in _FACTORY_ADMIN_ROLES:
        raise AuthorizationException(
            "Insufficient permissions to delete notification targets.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )
    NotificationTargetService.delete_target(
        db,
        factory_id=user.factory_id,
        target_id=target_id,
        actor_user_id=user.user_id,
        actor_role=user.role,
    )
    db.commit()
    return APIResponse(
        status="success",
        data={"deleted": True, "id": str(target_id)},
        meta=APIResponseMeta(factory_id=user.factory_id),
    )
