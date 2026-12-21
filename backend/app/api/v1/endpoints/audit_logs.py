"""
app/api/v1/endpoints/audit_logs.py
Tenant-scoped REST API for security & operational audit logs (/api/v1/audit-logs).
"""
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ....core.database import get_db, set_tenant_context
from ....core.security import AuthorizationException
from ....schemas.audit import AuditLogListResponse, AuditLogResponse
from ....schemas.common import APIResponse, APIResponseMeta
from ....services.audit_service import AuditService
from ...deps import AuthenticatedUser, get_current_user_context

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])

_AUDIT_READ_ROLES = frozenset({"factory_manager", "factory_admin", "platform_admin"})


def _get_scoped_db(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_db),
) -> Session:
    set_tenant_context(db, factory_id=user.factory_id, user_id=user.user_id)
    return db


@router.get(
    "",
    response_model=APIResponse[AuditLogListResponse],
    status_code=status.HTTP_200_OK,
    summary="List Factory Security & Operational Audit Logs",
)
def list_audit_logs(
    action: Optional[str] = Query(default=None),
    resource_type: Optional[str] = Query(default=None),
    actor_user_id: Optional[uuid.UUID] = Query(default=None),
    outcome: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(_get_scoped_db),
) -> APIResponse[AuditLogListResponse]:
    if (user.role or "").strip().lower() not in _AUDIT_READ_ROLES:
        raise AuthorizationException(
            "Insufficient permissions to read audit logs.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )
    items, total = AuditService.list_logs(
        db=db,
        factory_id=user.factory_id,
        action=action,
        resource_type=resource_type,
        actor_user_id=actor_user_id,
        outcome=outcome,
        limit=limit,
        offset=offset,
    )
    return APIResponse(
        status="success",
        data=AuditLogListResponse(
            items=[AuditLogResponse.model_validate(i) for i in items],
            total=total,
            limit=limit,
            offset=offset,
        ),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )
