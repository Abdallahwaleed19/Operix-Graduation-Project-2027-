"""
app/api/v1/endpoints/rules.py
REST API endpoints for Safety Rule Builder, Dynamic AI Class Rules, and Natural-Language -> Rules.
"""
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from ....core.security import AuthorizationException
from ....schemas.common import APIResponse, APIResponseMeta
from ....schemas.rules import (
    NaturalLanguageRuleRequest,
    NaturalLanguageRuleResponse,
    SafetyRuleCreate,
    SafetyRuleListResponse,
    SafetyRuleResponse,
    SafetyRuleStatusUpdate,
    SafetyRuleUpdate,
)
from ....services.nl_rule_service import NaturalLanguageRuleService
from ....services.rule_service import RuleService
from ...deps import AuthenticatedUser, get_authenticated_tenant_db, get_current_user_context

router = APIRouter(prefix="/rules", tags=["Safety Rule Builder"])

_RULE_WRITE_ROLES = frozenset({"safety_supervisor", "factory_manager", "factory_admin", "platform_admin"})


def _require_rule_writer(user: AuthenticatedUser) -> None:
    if (user.role or "").strip().lower() not in _RULE_WRITE_ROLES:
        raise AuthorizationException(
            "Insufficient permissions to manage safety rules.",
            error_code="INSUFFICIENT_PERMISSIONS",
        )


@router.post(
    "",
    response_model=APIResponse[SafetyRuleResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a new Safety Rule",
    description="Registers a safety rule scoped to factory, zone, department, or sensor.",
)
def create_rule(
    rule_in: SafetyRuleCreate,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[SafetyRuleResponse]:
    """Create a new safety rule with scope exclusivity enforcement."""
    _require_rule_writer(user)
    rule = RuleService.create_rule(db=db, factory_id=user.factory_id, rule_in=rule_in)
    return APIResponse(
        status="success",
        data=SafetyRuleResponse.model_validate(rule),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.post(
    "/from-natural-language",
    response_model=APIResponse[NaturalLanguageRuleResponse],
    status_code=status.HTTP_200_OK,
    summary="Compile Natural Language (Arabic/English) into a Structured Safety Rule",
)
def compile_natural_language_rule(
    req: NaturalLanguageRuleRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[NaturalLanguageRuleResponse]:
    _require_rule_writer(user)
    parsed = NaturalLanguageRuleService.parse_prompt(
        db=db,
        factory_id=user.factory_id,
        prompt=req.prompt,
    )
    created_resp: Optional[SafetyRuleResponse] = None
    if req.auto_create:
        created = RuleService.create_rule(
            db=db,
            factory_id=user.factory_id,
            rule_in=parsed["rule_preview"],
        )
        created_resp = SafetyRuleResponse.model_validate(created)

    return APIResponse(
        status="success",
        data=NaturalLanguageRuleResponse(
            parser_mode=parsed["parser_mode"],
            explanation=parsed["explanation"],
            rule_preview=parsed["rule_preview"],
            created_rule=created_resp,
        ),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "",
    response_model=APIResponse[SafetyRuleListResponse],
    status_code=status.HTTP_200_OK,
    summary="List Safety Rules",
    description="Retrieve all configured safety rules for the tenant factory with optional filters.",
)
def list_rules(
    is_enabled: Optional[bool] = Query(default=None, description="Filter by active state"),
    event_type: Optional[str] = Query(default=None, description="Filter by target event type"),
    limit: int = Query(default=50, ge=1, le=200, description="Max records to return"),
    offset: int = Query(default=0, ge=0, description="Offset for pagination"),
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[SafetyRuleListResponse]:
    """List rules for the tenant."""
    rules, total = RuleService.list_rules(
        db=db,
        factory_id=user.factory_id,
        is_enabled=is_enabled,
        event_type=event_type,
        limit=limit,
        offset=offset,
    )
    data = SafetyRuleListResponse(
        items=[SafetyRuleResponse.model_validate(r) for r in rules],
        total=total,
    )
    return APIResponse(
        status="success",
        data=data,
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.get(
    "/{rule_id}",
    response_model=APIResponse[SafetyRuleResponse],
    status_code=status.HTTP_200_OK,
    summary="Get Safety Rule by ID",
)
def get_rule(
    rule_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[SafetyRuleResponse]:
    """Retrieve details of a single safety rule."""
    rule = RuleService.get_rule(db=db, factory_id=user.factory_id, rule_id=rule_id)
    return APIResponse(
        status="success",
        data=SafetyRuleResponse.model_validate(rule),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.put(
    "/{rule_id}",
    response_model=APIResponse[SafetyRuleResponse],
    status_code=status.HTTP_200_OK,
    summary="Update Safety Rule",
    description="Updates safety rule configuration and increments rule version.",
)
def update_rule(
    rule_id: uuid.UUID,
    rule_in: SafetyRuleUpdate,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[SafetyRuleResponse]:
    """Update rule configuration."""
    _require_rule_writer(user)
    rule = RuleService.update_rule(
        db=db,
        factory_id=user.factory_id,
        rule_id=rule_id,
        rule_in=rule_in,
    )
    return APIResponse(
        status="success",
        data=SafetyRuleResponse.model_validate(rule),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.patch(
    "/{rule_id}/status",
    response_model=APIResponse[SafetyRuleResponse],
    status_code=status.HTTP_200_OK,
    summary="Toggle Safety Rule status",
)
def update_rule_status(
    rule_id: uuid.UUID,
    status_in: SafetyRuleStatusUpdate,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[SafetyRuleResponse]:
    """Enable or disable an existing safety rule."""
    _require_rule_writer(user)
    rule = RuleService.update_rule_status(
        db=db,
        factory_id=user.factory_id,
        rule_id=rule_id,
        status_in=status_in,
    )
    return APIResponse(
        status="success",
        data=SafetyRuleResponse.model_validate(rule),
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.delete(
    "/{rule_id}",
    response_model=APIResponse[dict],
    status_code=status.HTTP_200_OK,
    summary="Delete Safety Rule",
)
def delete_rule(
    rule_id: uuid.UUID,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    """Delete a safety rule."""
    _require_rule_writer(user)
    RuleService.delete_rule(db=db, factory_id=user.factory_id, rule_id=rule_id)
    return APIResponse(
        status="success",
        data={"deleted": True, "rule_id": str(rule_id)},
        meta=APIResponseMeta(factory_id=user.factory_id),
    )
