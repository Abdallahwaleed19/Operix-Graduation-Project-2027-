"""
app/api/v1/endpoints/onboarding.py
REST API for Self-Service Global Factory Onboarding, Subscription Plans & Quotas (Item 1),
and Multi-Region MediaMTX Routing (Item 4).
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ....core.database import get_db
from ....core.security import AuthorizationException
from ....schemas.common import APIResponse, APIResponseMeta
from ....services.onboarding_service import (
    SUBSCRIPTION_PLANS,
    OnboardingService,
    get_media_regions,
)
from ...deps import AuthenticatedUser, get_authenticated_tenant_db, get_current_user_context

router = APIRouter(prefix="/onboarding", tags=["Global SaaS Onboarding & Billing"])

_ADMIN_ROLES = frozenset({"factory_admin", "platform_admin"})


def _require_admin(user: AuthenticatedUser) -> None:
    if (user.role or "").strip().lower() not in _ADMIN_ROLES:
        raise AuthorizationException("Only Factory Administrators can manage billing or region settings.", error_code="INSUFFICIENT_PERMISSIONS")


class RegisterFactoryRequest(BaseModel):
    factory_name: str = Field(..., min_length=2, max_length=120)
    factory_slug: Optional[str] = Field(default=None, max_length=60)
    admin_full_name: str = Field(..., min_length=2, max_length=120)
    admin_email: str = Field(..., min_length=5, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    admin_password: str = Field(..., min_length=8, max_length=72)
    timezone: str = Field(default="UTC", max_length=40)
    subscription_plan: str = Field(default="growth")
    media_region: str = Field(default="eu-central")


class CheckoutPlanRequest(BaseModel):
    target_plan: str = Field(..., description="'starter' | 'growth' | 'enterprise'")
    provider: str = Field(default="stripe", description="'stripe' | 'paymob' | 'manual'")
    success_url: Optional[str] = None
    cancel_url: Optional[str] = None


class MediaRegionUpdateRequest(BaseModel):
    media_region: str = Field(..., min_length=2, max_length=40)


@router.get("/plans", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def get_public_plans() -> APIResponse[dict]:
    """Public catalog of Operix Global SaaS subscription plans & streaming regions."""
    return APIResponse(
        status="success",
        data={
            "plans": list(SUBSCRIPTION_PLANS.values()),
            "regions": list(get_media_regions().values()),
        },
    )


@router.post("/register-factory", response_model=APIResponse[dict], status_code=status.HTTP_201_CREATED)
def register_factory_self_service(
    req: RegisterFactoryRequest,
    db: Session = Depends(get_db),
) -> APIResponse[dict]:
    """Self-service onboarding: provisions a brand-new isolated factory tenant + admin user + starter rules + JWT."""
    res = OnboardingService.register_factory(
        db,
        factory_name=req.factory_name,
        factory_slug=req.factory_slug,
        admin_full_name=req.admin_full_name,
        admin_email=str(req.admin_email),
        admin_password=req.admin_password,
        timezone_name=req.timezone,
        subscription_plan=req.subscription_plan,
        media_region=req.media_region,
    )
    db.commit()
    return APIResponse(status="success", data=res)


@router.get("/subscription", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def get_factory_subscription(
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    summary = OnboardingService.get_subscription_summary(db, user.factory_id)
    return APIResponse(status="success", data=summary, meta=APIResponseMeta(factory_id=user.factory_id))


@router.post("/subscription/checkout", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def checkout_or_switch_subscription(
    req: CheckoutPlanRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_admin(user)
    res = OnboardingService.create_checkout_or_switch_plan(
        db,
        factory_id=user.factory_id,
        target_plan=req.target_plan,
        provider=req.provider,
        success_url=req.success_url,
        cancel_url=req.cancel_url,
    )
    return APIResponse(status="success", data=res, meta=APIResponseMeta(factory_id=user.factory_id))


@router.get("/media-regions", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def list_media_regions(
    user: AuthenticatedUser = Depends(get_current_user_context),
) -> APIResponse[dict]:
    return APIResponse(
        status="success",
        data={"regions": list(get_media_regions().values())},
        meta=APIResponseMeta(factory_id=user.factory_id),
    )


@router.patch("/media-region", response_model=APIResponse[dict], status_code=status.HTTP_200_OK)
def update_factory_media_region(
    req: MediaRegionUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user_context),
    db: Session = Depends(get_authenticated_tenant_db),
) -> APIResponse[dict]:
    _require_admin(user)
    res = OnboardingService.update_media_region(db, user.factory_id, req.media_region)
    return APIResponse(status="success", data=res, meta=APIResponseMeta(factory_id=user.factory_id))
