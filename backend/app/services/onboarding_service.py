"""
app/services/onboarding_service.py
Service layer for Axis 1:
  - Item 1: Self-Service Global Factory Onboarding (creates isolated tenant factory + admin + RBAC + starter rules + JWT)
  - Item 1: Subscription Plans & Quota Enforcement (Starter / Growth / Enterprise + pluggable Stripe / Paymob checkout)
  - Item 4: Multi-Region MediaMTX Routing Registry
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re
from typing import Any, Dict, List, Optional
import urllib.parse
import urllib.request
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import set_tenant_context
from ..core.errors import OperixException
from ..core.logging import logger
from ..core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
)
from ..models.ai_platform import AIModel
from ..models.enums import EventType, FactoryStatus, SeverityLevel, TokenPurpose, UserStatus
from ..models.operational import Camera, Department, SafetyRule
from ..models.tenant import AuthToken, Factory, FactoryMembership, Role, User

SUBSCRIPTION_PLANS: Dict[str, Dict[str, Any]] = {
    "starter": {
        "code": "starter",
        "name": "Starter Plant",
        "currency": "EGP",
        "price_monthly_egp": 3500,
        "max_cameras": 4,
        "max_models": 3,
        "features": [
            "Up to 4 RTSP/ONVIF cameras",
            "Up to 3 custom AI models per factory",
            "Built-in PPE & Fall Detection + Email/Telegram Alerts",
            "Row-Level Security (FORCE RLS) tenant isolation",
        ],
    },
    "growth": {
        "code": "growth",
        "name": "Growth Industrial",
        "currency": "EGP",
        "price_monthly_egp": 12000,
        "max_cameras": 16,
        "max_models": 10,
        "features": [
            "Up to 16 RTSP/ONVIF cameras",
            "Up to 10 custom AI models + Open-Vocabulary prompts",
            "AI Calibration Studio + Active Learning + Natural-Language Rules",
            "Hybrid RAG Bilingual AI Assistant + Multi-Region WebRTC",
        ],
    },
    "enterprise": {
        "code": "enterprise",
        "name": "Enterprise Global",
        "currency": "EGP",
        "price_monthly_egp": 35000,
        "max_cameras": 100,
        "max_models": 50,
        "features": [
            "Up to 100 cameras across departments",
            "Up to 50 custom AI models + Serverless GPU Replay Fine-Tuning",
            "Dedicated R2/S3 bucket prefix + Multi-Region MediaMTX clusters",
            "Priority SLA, Audit Logs & custom ERP/SCADA webhooks",
        ],
    },
}

DEFAULT_MEDIA_REGIONS: Dict[str, Dict[str, str]] = {
    "eu-central": {
        "code": "eu-central",
        "label": "Europe Central (Frankfurt / Stockholm)",
        "public_url": settings.MEDIAMTX_PUBLIC_URL.rstrip("/"),
        "whip_url": settings.MEDIAMTX_WHIP_BASE_URL.rstrip("/"),
    },
    "me-central": {
        "code": "me-central",
        "label": "Middle East & North Africa (Cairo / UAE)",
        "public_url": settings.MEDIAMTX_PUBLIC_URL.rstrip("/"),
        "whip_url": settings.MEDIAMTX_WHIP_BASE_URL.rstrip("/"),
    },
    "us-east": {
        "code": "us-east",
        "label": "US East (N. Virginia)",
        "public_url": settings.MEDIAMTX_PUBLIC_URL.rstrip("/"),
        "whip_url": settings.MEDIAMTX_WHIP_BASE_URL.rstrip("/"),
    },
}

_SLUG_RE = re.compile(r"[^a-z0-9-]+")


def get_media_regions() -> Dict[str, Dict[str, str]]:
    """Return Multi-Region MediaMTX routing table (from MEDIAMTX_REGIONS_JSON or safe defaults)."""
    regions = {k: dict(v) for k, v in DEFAULT_MEDIA_REGIONS.items()}
    raw = (settings.MEDIAMTX_REGIONS_JSON or "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                for code, cfg in parsed.items():
                    if isinstance(cfg, dict) and cfg.get("public_url") and cfg.get("whip_url"):
                        regions[str(code)] = {
                            "code": str(code),
                            "label": str(cfg.get("label") or code),
                            "public_url": str(cfg["public_url"]).rstrip("/"),
                            "whip_url": str(cfg["whip_url"]).rstrip("/"),
                        }
        except Exception as exc:
            logger.warning("Failed to parse MEDIAMTX_REGIONS_JSON: %s", exc)
    return regions


def resolve_factory_media_urls(media_region: Optional[str]) -> Dict[str, str]:
    regions = get_media_regions()
    code = (media_region or "eu-central").strip().lower()
    if code in regions:
        return regions[code]
    return {
        "code": code,
        "label": code,
        "public_url": settings.MEDIAMTX_PUBLIC_URL.rstrip("/"),
        "whip_url": settings.MEDIAMTX_WHIP_BASE_URL.rstrip("/"),
    }


def _slugify(name: str) -> str:
    base = _SLUG_RE.sub("-", (name or "").strip().lower()).strip("-")
    return (base[:45] or "factory") + "-" + uuid.uuid4().hex[:5]


class OnboardingService:
    """Self-service global factory onboarding, subscriptions, quotas, and Multi-Region MediaMTX."""

    @classmethod
    def register_factory(
        cls,
        db: Session,
        *,
        factory_name: str,
        admin_full_name: str,
        admin_email: str,
        admin_password: str,
        factory_slug: Optional[str] = None,
        timezone_name: str = "UTC",
        subscription_plan: str = "growth",
        media_region: str = "eu-central",
    ) -> Dict[str, Any]:
        plan_key = (subscription_plan or "growth").strip().lower()
        if plan_key not in SUBSCRIPTION_PLANS:
            raise OperixException(
                f"Invalid subscription_plan '{plan_key}'. Choose starter, growth, or enterprise.",
                status_code=422,
                error_code="INVALID_SUBSCRIPTION_PLAN",
            )
        plan = SUBSCRIPTION_PLANS[plan_key]

        norm_email = (admin_email or "").strip().lower()
        existing_user = db.execute(select(User).where(func.lower(User.email) == norm_email)).scalar_one_or_none()
        if existing_user is not None:
            raise OperixException(
                "An account with this email already exists. Please sign in instead.",
                status_code=409,
                error_code="EMAIL_ALREADY_REGISTERED",
            )

        slug = _SLUG_RE.sub("-", (factory_slug or "").strip().lower()).strip("-") if factory_slug else _slugify(factory_name)
        if not slug:
            slug = _slugify(factory_name)
        existing_slug = db.execute(select(Factory).where(Factory.slug == slug)).scalar_one_or_none()
        if existing_slug is not None:
            slug = f"{slug[:50]}-{uuid.uuid4().hex[:4]}"

        # Ensure factory_admin role exists
        admin_role = db.execute(select(Role).where(Role.code == "factory_admin")).scalar_one_or_none()
        if admin_role is None:
            admin_role = Role(code="factory_admin", name="Factory Administrator")
            db.add(admin_role)
            db.flush()

        new_factory_id = uuid.uuid4()
        new_user_id = uuid.uuid4()
        now = datetime.now(timezone.utc)

        # Establish tenant RLS context for the brand-new factory BEFORE inserting under FORCE RLS
        set_tenant_context(db, factory_id=new_factory_id, user_id=new_user_id)

        regions = get_media_regions()
        resolved_region = media_region if media_region in regions else "eu-central"

        factory = Factory(
            id=new_factory_id,
            name=factory_name.strip(),
            slug=slug,
            status=FactoryStatus.ACTIVE,
            timezone=(timezone_name or "UTC").strip()[:40],
            evidence_retention_days=30 if plan_key == "starter" else 90 if plan_key == "growth" else 365,
            subscription_plan=plan_key,
            max_cameras=plan["max_cameras"],
            max_models=plan["max_models"],
            billing_status="active",
            media_region=resolved_region,
        )
        db.add(factory)

        user = User(
            id=new_user_id,
            email=norm_email,
            password_hash=hash_password(admin_password),
            full_name=admin_full_name.strip(),
            status=UserStatus.ACTIVE,
            is_platform_admin=False,
            activated_at=now,
            last_login_at=now,
            password_changed_at=now,
        )
        db.add(user)
        db.flush()

        membership = FactoryMembership(
            factory_id=factory.id,
            user_id=user.id,
            role_id=admin_role.id,
            is_active=True,
        )
        db.add(membership)

        # Seed default Operations Department + baseline PPE & Fall rules so the new tenant is immediately operational
        default_dept = Department(factory_id=factory.id, name="General Operations")
        db.add(default_dept)

        db.add_all([
            SafetyRule(
                factory_id=factory.id,
                name="Default PPE Compliance Rule",
                event_type=EventType.PPE_VIOLATION,
                severity=SeverityLevel.HIGH,
                min_confidence=0.55,
                notify=True,
                is_enabled=True,
            ),
            SafetyRule(
                factory_id=factory.id,
                name="Default Worker Fall Detection Rule",
                event_type=EventType.FALL,
                severity=SeverityLevel.CRITICAL,
                min_confidence=0.50,
                notify=True,
                is_enabled=True,
            ),
        ])

        refresh_raw = generate_refresh_token()
        db.add(
            AuthToken(
                user_id=user.id,
                purpose=TokenPurpose.REFRESH,
                token_hash=hash_refresh_token(refresh_raw),
                expires_at=now + timedelta(days=7),
            )
        )
        db.flush()

        access_token = create_access_token(
            {
                "sub": str(user.id),
                "factory_id": str(factory.id),
                "role": admin_role.code,
                "email": user.email,
            }
        )

        return {
            "factory": {
                "id": str(factory.id),
                "name": factory.name,
                "slug": factory.slug,
                "subscription_plan": factory.subscription_plan,
                "max_cameras": factory.max_cameras,
                "max_models": factory.max_models,
                "media_region": factory.media_region,
                "timezone": factory.timezone,
            },
            "user": {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "role": admin_role.code,
                "factory_id": str(factory.id),
                "factory_name": factory.name,
            },
            "access_token": access_token,
            "refresh_token": refresh_raw,
            "token_type": "bearer",
            "expires_in": 12 * 3600,
        }

    @classmethod
    def get_subscription_summary(cls, db: Session, factory_id: uuid.UUID) -> Dict[str, Any]:
        factory = db.execute(select(Factory).where(Factory.id == factory_id)).scalar_one()
        cam_count = int(
            db.execute(select(func.count()).select_from(Camera).where(Camera.factory_id == factory_id)).scalar_one()
        )
        model_count = int(
            db.execute(
                select(func.count()).select_from(AIModel).where(
                    AIModel.factory_id == factory_id,
                    AIModel.status != "archived",
                )
            ).scalar_one()
        )
        regions = get_media_regions()
        return {
            "factory_id": str(factory.id),
            "factory_name": factory.name,
            "subscription_plan": factory.subscription_plan,
            "billing_status": factory.billing_status,
            "billing_provider": factory.billing_provider,
            "media_region": factory.media_region,
            "media_endpoint": resolve_factory_media_urls(factory.media_region),
            "usage": {
                "cameras_used": cam_count,
                "max_cameras": factory.max_cameras,
                "models_used": model_count,
                "max_models": factory.max_models,
            },
            "plans": list(SUBSCRIPTION_PLANS.values()),
            "regions": list(regions.values()),
            "billing_gateways": {
                "stripe_live_configured": bool(settings.STRIPE_SECRET_KEY),
                "paymob_live_configured": bool(settings.PAYMOB_API_KEY and settings.PAYMOB_INTEGRATION_ID),
            },
        }

    @classmethod
    def create_checkout_or_switch_plan(
        cls,
        db: Session,
        *,
        factory_id: uuid.UUID,
        target_plan: str,
        provider: str = "stripe",
        success_url: Optional[str] = None,
        cancel_url: Optional[str] = None,
    ) -> Dict[str, Any]:
        plan_key = (target_plan or "").strip().lower()
        if plan_key not in SUBSCRIPTION_PLANS:
            raise OperixException("Unknown subscription plan.", status_code=422, error_code="INVALID_SUBSCRIPTION_PLAN")
        prov = (provider or "stripe").strip().lower()
        if prov not in ("stripe", "paymob", "manual"):
            raise OperixException("provider must be 'stripe', 'paymob', or 'manual'.", status_code=422, error_code="INVALID_PROVIDER")

        plan = SUBSCRIPTION_PLANS[plan_key]
        factory = db.execute(select(Factory).where(Factory.id == factory_id)).scalar_one()

        # Live Stripe Checkout session if STRIPE_SECRET_KEY is configured
        if prov == "stripe" and settings.STRIPE_SECRET_KEY:
            try:
                form = urllib.parse.urlencode({
                    "mode": "subscription",
                    "success_url": success_url or f"{settings.FRONTEND_APP_URL}/settings/factory?billing=success&plan={plan_key}",
                    "cancel_url": cancel_url or f"{settings.FRONTEND_APP_URL}/settings/factory?billing=canceled",
                    "line_items[0][price_data][currency]": "egp",
                    "line_items[0][price_data][unit_amount]": str(plan["price_monthly_egp"] * 100),
                    "line_items[0][price_data][recurring][interval]": "month",
                    "line_items[0][price_data][product_data][name]": f"Operix {plan['name']}",
                    "line_items[0][quantity]": "1",
                    "metadata[factory_id]": str(factory_id),
                    "metadata[plan]": plan_key,
                }).encode("utf-8")
                req = urllib.request.Request(
                    "https://api.stripe.com/v1/checkout/sessions",
                    data=form,
                    headers={
                        "Authorization": f"Bearer {settings.STRIPE_SECRET_KEY}",
                        "Content-Type": "application/x-www-form-urlencoded",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=10.0) as resp:
                    session_data = json.loads(resp.read().decode("utf-8"))
                    return {
                        "mode": "live_checkout",
                        "provider": "stripe",
                        "checkout_url": session_data.get("url"),
                        "session_id": session_data.get("id"),
                        "target_plan": plan_key,
                    }
            except Exception as exc:
                logger.warning("Live Stripe checkout failed; falling back to sandbox upgrade: %s", exc)

        # Sandbox / immediate commercial plan activation when billing gateway keys aren't attached yet
        factory.subscription_plan = plan_key
        factory.max_cameras = plan["max_cameras"]
        factory.max_models = plan["max_models"]
        factory.billing_provider = prov
        factory.billing_status = "active"
        db.flush()
        return {
            "mode": "sandbox_instant_activation",
            "provider": prov,
            "checkout_url": None,
            "target_plan": plan_key,
            "max_cameras": factory.max_cameras,
            "max_models": factory.max_models,
            "message": f"Plan upgraded to {plan['name']} (up to {plan['max_cameras']} cameras & {plan['max_models']} AI models).",
        }

    @classmethod
    def update_media_region(cls, db: Session, factory_id: uuid.UUID, media_region: str) -> Dict[str, Any]:
        regions = get_media_regions()
        code = (media_region or "").strip().lower()
        if code not in regions:
            raise OperixException(
                f"Unknown media_region '{code}'. Supported: {sorted(regions.keys())}",
                status_code=422,
                error_code="INVALID_MEDIA_REGION",
            )
        factory = db.execute(select(Factory).where(Factory.id == factory_id)).scalar_one()
        factory.media_region = code
        db.flush()
        return {
            "factory_id": str(factory.id),
            "media_region": code,
            "media_endpoint": regions[code],
        }
